use super::{Adjacency, Base, Direction, Entries, Graph, Neighbor, Rows, snapshot};
use rusqlite::{Connection, Error, Result, Transaction};
use std::{
    collections::BTreeSet,
    path::{Path, PathBuf},
    sync::Arc,
};

#[derive(Clone, Copy)]
pub enum Change {
    AddNode(u32),
    Connect {
        relation: u32,
        source: u32,
        kind: u32,
        target: u32,
    },
    Disconnect(u32),
}

pub struct Store {
    pub(super) db: Connection,
    pub(super) graph: Graph,
    pub(super) path: Option<PathBuf>,
}

impl Store {
    pub fn open(path: impl AsRef<Path>) -> Result<Self> {
        Self::initialize(path.as_ref(), false, false)
    }
    /// Prefer an existing checked snapshot, rebuilding from SQLite on cache miss.
    pub fn open_mapped(path: impl AsRef<Path>) -> Result<Self> {
        Self::initialize(path.as_ref(), true, false)
    }

    pub(super) fn initialize(path: &Path, mapped: bool, semantic: bool) -> Result<Self> {
        let mut db = Connection::open(path)?;
        let path = db.path().filter(|s| !s.is_empty()).map(PathBuf::from);
        db.execute_batch("PRAGMA foreign_keys = ON;")?;
        let tx = db.transaction()?;
        tx.execute_batch(
            "CREATE TABLE IF NOT EXISTS graph_state(
                id INTEGER PRIMARY KEY CHECK(id = 1),
                revision INTEGER NOT NULL CHECK(revision >= 0)
             ) STRICT;
             INSERT OR IGNORE INTO graph_state VALUES(1, 0);
             CREATE TABLE IF NOT EXISTS graph_node(
                id INTEGER PRIMARY KEY CHECK(id BETWEEN 0 AND 4294967295)
             ) STRICT;
             CREATE TABLE IF NOT EXISTS graph_edge(
                id INTEGER PRIMARY KEY CHECK(id BETWEEN 0 AND 4294967295),
                source INTEGER NOT NULL REFERENCES graph_node(id),
                kind INTEGER NOT NULL CHECK(kind BETWEEN 0 AND 4294967295),
                target INTEGER NOT NULL REFERENCES graph_node(id)
             ) STRICT;
             CREATE INDEX IF NOT EXISTS graph_out ON graph_edge(source,kind,target);
             CREATE INDEX IF NOT EXISTS graph_in ON graph_edge(target,kind,source);
             CREATE TABLE IF NOT EXISTS graph_cache(
                id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL, name TEXT NOT NULL, digest TEXT NOT NULL
             ) STRICT;
             CREATE TABLE IF NOT EXISTS graph_dirty(
                node INTEGER NOT NULL REFERENCES graph_node(id), inbound INTEGER NOT NULL CHECK(inbound IN (0,1)),
                PRIMARY KEY(node,inbound)
             ) STRICT;",
        )?;
        let managed = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM sqlite_schema WHERE name='cognition_workspace')",
            [],
            |r| r.get::<_, bool>(0),
        )?;
        if !semantic && managed {
            return Err(Error::InvalidQuery);
        }
        let graph = if mapped
            && let Some(path) = &path
            && let Ok(graph) = snapshot::restore(&tx, path)
        {
            graph
        } else {
            load(&tx)?
        };
        tx.commit()?;
        Ok(Self { db, graph, path })
    }

    pub fn graph(&self) -> &Graph {
        &self.graph
    }

    /// Pinned clones keep the old topology after this handle advances.
    pub fn apply(&mut self, expected: i64, changes: &[Change]) -> Result<()> {
        if changes.is_empty() {
            return Ok(());
        }
        if expected != self.graph.revision {
            return Err(Error::QueryReturnedNoRows);
        }
        let tx = self.db.transaction()?;
        if tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM sqlite_schema WHERE name='cognition_workspace')",
            [],
            |r| r.get::<_, bool>(0),
        )? {
            return Err(Error::InvalidQuery);
        }
        advance(&tx, expected)?;
        let update = stage(&tx, &self.graph, changes)?;
        tx.commit()?;
        update.publish(&mut self.graph);
        Ok(())
    }
}

pub(super) fn revision(tx: &Connection) -> Result<i64> {
    tx.query_row("SELECT revision FROM graph_state WHERE id=1", [], |r| {
        r.get(0)
    })
}

pub(super) fn advance(tx: &Transaction<'_>, expected: i64) -> Result<()> {
    if tx.execute(
        "UPDATE graph_state SET revision=revision+1 WHERE id=1 AND revision=?1",
        [expected],
    )? != 1
    {
        return Err(Error::QueryReturnedNoRows);
    }
    Ok(())
}

pub(super) enum Update {
    Rebuilt(Graph),
    Patch(Rows),
}
impl Update {
    pub(super) fn publish(self, graph: &mut Graph) {
        match self {
            Self::Rebuilt(next) => *graph = next,
            Self::Patch(rows) => {
                graph.revision += 1;
                if !rows.is_empty() {
                    Arc::make_mut(&mut graph.overlay).extend(rows);
                }
            }
        }
    }
}

pub(super) fn stage(tx: &Transaction<'_>, current: &Graph, changes: &[Change]) -> Result<Update> {
    use Direction::*;
    let mut touched = BTreeSet::new();
    let mut node = tx.prepare("INSERT INTO graph_node(id) VALUES(?1)")?;
    let mut connect =
        tx.prepare("INSERT INTO graph_edge(id,source,kind,target) VALUES(?1,?2,?3,?4)")?;
    let mut disconnect =
        tx.prepare("DELETE FROM graph_edge WHERE id=?1 RETURNING source,target")?;
    for &change in changes {
        let (source, target) = match change {
            Change::AddNode(id) => {
                node.execute([id])?;
                (id, id)
            }
            Change::Connect {
                relation,
                source,
                kind,
                target,
            } => {
                connect.execute([relation, source, kind, target])?;
                (source, target)
            }
            Change::Disconnect(id) => disconnect.query_row([id], |r| Ok((r.get(0)?, r.get(1)?)))?,
        };
        touched.insert((Outgoing, source));
        touched.insert((Incoming, target));
    }
    if !touched.is_empty()
        && tx.query_row("SELECT EXISTS(SELECT 1 FROM graph_cache)", [], |r| {
            r.get::<_, bool>(0)
        })?
    {
        let mut mark = tx.prepare("INSERT OR IGNORE INTO graph_dirty VALUES(?1,?2)")?;
        for &(dir, node) in &touched {
            mark.execute([node, u32::from(dir == Incoming)])?;
        }
    }
    let limit = (current.base.nodes.len() / 4).max(512);
    if current.mapping_limit().is_none()
        && !touched.is_empty()
        && (current.base.nodes.is_empty() || current.overlay.len() + touched.len() > limit)
    {
        return load(tx).map(Update::Rebuilt);
    }
    read_rows(tx, touched).map(Update::Patch)
}

pub(super) fn read_rows(
    tx: &Connection,
    touched: impl IntoIterator<Item = (Direction, u32)>,
) -> Result<Rows> {
    let mut out = tx
        .prepare("SELECT kind,target,id FROM graph_edge WHERE source=?1 ORDER BY kind,target,id")?;
    let mut inc = tx
        .prepare("SELECT kind,source,id FROM graph_edge WHERE target=?1 ORDER BY kind,source,id")?;
    let mut result = Rows::new();
    for (dir, node) in touched {
        let stmt = match dir {
            Direction::Outgoing => &mut out,
            Direction::Incoming => &mut inc,
        };
        let entries = stmt
            .query_map([node], |r| {
                Ok(Neighbor {
                    kind: r.get(0)?,
                    node: r.get(1)?,
                    relation: r.get(2)?,
                })
            })?
            .collect::<Result<Vec<_>>>()?;
        result.insert((dir, node), entries.into());
    }
    Ok(result)
}

pub(super) fn load(tx: &Transaction<'_>) -> Result<Graph> {
    let nodes = tx
        .prepare("SELECT id FROM graph_node ORDER BY id")?
        .query_map([], |r| r.get::<_, u32>(0))?
        .collect::<Result<Box<[_]>>>()?;
    let count: u32 = tx.query_row("SELECT count(*) FROM graph_edge", [], |r| r.get(0))?;
    let outgoing = adjacency(
        tx,
        &nodes,
        count,
        "SELECT source,kind,target,id FROM graph_edge ORDER BY source,kind,target,id",
    )?;
    let incoming = adjacency(
        tx,
        &nodes,
        count,
        "SELECT target,kind,source,id FROM graph_edge ORDER BY target,kind,source,id",
    )?;
    Ok(Graph::new(
        revision(tx)?,
        Base {
            nodes,
            outgoing,
            incoming,
        },
    ))
}

/// Merge the ordered edge stream with all node IDs, including isolated nodes.
fn adjacency(tx: &Transaction<'_>, nodes: &[u32], count: u32, sql: &str) -> Result<Adjacency> {
    let mut offsets = Vec::with_capacity(nodes.len() + 1);
    let mut entries = Vec::with_capacity(count as usize);
    let mut stmt = tx.prepare(sql)?;
    let mut rows = stmt.query([])?;
    let mut row = rows.next()?;
    for &id in nodes {
        offsets.push(entries.len() as u32);
        while let Some(edge) = row {
            if edge.get::<_, u32>(0)? != id {
                break;
            }
            entries.push(Neighbor {
                kind: edge.get(1)?,
                node: edge.get(2)?,
                relation: edge.get(3)?,
            });
            row = rows.next()?;
        }
    }
    if row.is_some() || entries.len() != count as usize {
        return Err(Error::InvalidQuery);
    }
    offsets.push(count);
    Ok(Adjacency {
        offsets: offsets.into_boxed_slice(),
        entries: Entries::Memory(entries.into_boxed_slice()),
    })
}
