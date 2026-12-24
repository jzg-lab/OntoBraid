//! SQLite maps a private, immutable file containing packed CSR pages. The
//! source database owns its generation and digest. No mapped memory escapes
//! the pager. No unchecked Rust casts or dependence on struct padding.
use super::{Adjacency, Base, Direction, Entries, Graph, Neighbor, Store, storage};
use crate::support::{hex, nonce};
use rusqlite::{Connection, Error, OpenFlags, OptionalExtension, Result, Transaction, params};
use std::{
    fs::{self, File},
    io::Read,
    ops::Range,
    path::{Path, PathBuf},
    sync::{Arc, Mutex},
};

const PAGE: usize = 256;
const FORMAT: i64 = 1;

fn bad<T>(_: T) -> Error {
    Error::InvalidQuery
}

struct Reader {
    db: Connection,
    // Adjacent rows usually fall on the same page. Keep the last decoded
    // page in each direction; the OS handles the rest.
    recent: [Option<(usize, Vec<Neighbor>)>; 2],
}
pub(super) struct Pages {
    pub(super) limit: u64,
    reader: Mutex<Reader>,
}
fn word(bytes: &[u8]) -> u32 {
    u32::from_le_bytes([bytes[0], bytes[1], bytes[2], bytes[3]])
}
impl Reader {
    fn page(&mut self, dir: usize, index: usize) -> Result<&[Neighbor]> {
        if self.recent[dir].as_ref().is_none_or(|p| p.0 != index) {
            let bytes: Vec<u8> = self
                .db
                .prepare_cached("SELECT data FROM blocks WHERE id=?1")?
                .query_row([index * 2 + dir], |row| row.get(0))?;
            let (records, tail) = bytes.as_chunks::<12>();
            if records.is_empty() || records.len() > PAGE || !tail.is_empty() {
                return Err(Error::InvalidQuery);
            }
            let entries = records
                .iter()
                .map(|b| Neighbor {
                    kind: word(b),
                    node: word(&b[4..]),
                    relation: word(&b[8..]),
                })
                .collect();
            self.recent[dir] = Some((index, entries));
        }
        Ok(&self.recent[dir].as_ref().unwrap().1)
    }
}

impl Pages {
    pub(super) fn window(
        &self,
        dir: Direction,
        range: Range<usize>,
        kind: Option<u32>,
        skip: usize,
        limit: usize,
    ) -> Result<Vec<Neighbor>> {
        let mut out = Vec::new();
        if range.is_empty() || limit == 0 {
            return Ok(out);
        }
        let mut reader = self.reader.lock().map_err(bad)?;
        let d = usize::from(dir == Direction::Incoming);
        let mut pos = range.start;
        if let Some(k) = kind {
            // A hub may span thousands of pages. Seek by kind before reading.
            let mut end = range.end;
            while pos < end {
                let mid = pos + (end - pos) / 2;
                let item = reader
                    .page(d, mid / PAGE)?
                    .get(mid % PAGE)
                    .ok_or(Error::InvalidQuery)?;
                if item.kind < k {
                    pos = mid + 1;
                } else {
                    end = mid;
                }
            }
        }
        pos = pos.saturating_add(skip);
        while pos < range.end && out.len() < limit {
            let part = reader.page(d, pos / PAGE)?;
            let count = (range.end - pos)
                .min(PAGE - pos % PAGE)
                .min(limit - out.len());
            let slice = part
                .get(pos % PAGE..pos % PAGE + count)
                .ok_or(Error::InvalidQuery)?;
            let take = kind.map_or(count, |k| slice.partition_point(|e| e.kind == k));
            out.extend_from_slice(&slice[..take]);
            if take < count {
                break;
            }
            pos += take;
        }
        Ok(out)
    }
}

fn pack(ids: &[u32]) -> Vec<u8> {
    ids.iter().flat_map(|n| n.to_le_bytes()).collect()
}
fn unpack(data: Vec<u8>) -> Result<Box<[u32]>> {
    let (words, tail) = data.as_chunks::<4>();
    if !tail.is_empty() {
        return Err(Error::InvalidQuery);
    }
    Ok(words.iter().copied().map(u32::from_le_bytes).collect())
}

fn write(path: &Path, graph: &Graph) -> Result<()> {
    let mut db = Connection::open(path)?;
    let tx = db.transaction()?;
    tx.execute_batch("CREATE TABLE layout(format INTEGER,revision INTEGER,ids BLOB,forward BLOB,reverse BLOB) STRICT;
        CREATE TABLE blocks(id INTEGER PRIMARY KEY,data BLOB NOT NULL) STRICT;")?;
    let base = &graph.base;
    tx.execute(
        "INSERT INTO layout VALUES(?,?,?,?,?)",
        params![
            FORMAT,
            graph.revision,
            pack(&base.nodes),
            pack(&base.outgoing.offsets),
            pack(&base.incoming.offsets)
        ],
    )?;
    {
        let mut insert = tx.prepare("INSERT INTO blocks VALUES(?,?)")?;
        for (dir, adj) in [&base.outgoing, &base.incoming].into_iter().enumerate() {
            let Entries::Memory(entries) = &adj.entries else {
                return Err(Error::InvalidQuery);
            };
            for (index, slice) in entries.chunks(PAGE).enumerate() {
                let mut data = Vec::with_capacity(slice.len() * 12);
                for edge in slice {
                    for n in [edge.kind, edge.node, edge.relation] {
                        data.extend(n.to_le_bytes());
                    }
                }
                insert.execute(params![index * 2 + dir, data])?;
            }
        }
    }
    tx.commit()
}

fn digest(path: &Path) -> Result<String> {
    let mut file = File::open(path).map_err(bad)?;
    let mut hash = ring::digest::Context::new(&ring::digest::SHA256);
    let mut chunk = [0u8; 32768];
    loop {
        let len = file.read(&mut chunk).map_err(bad)?;
        if len == 0 {
            break;
        }
        hash.update(&chunk[..len]);
    }
    Ok(hex(hash.finish().as_ref()))
}
fn location(path: &Path, name: &str) -> Result<PathBuf> {
    if name.len() != 32 || !name.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err(Error::InvalidQuery);
    }
    let mut file = path.as_os_str().to_owned();
    file.push(format!(".{name}.csr"));
    Ok(file.into())
}

pub(super) fn restore(tx: &Transaction<'_>, path: &Path) -> Result<Graph> {
    let (saved, name, sha): (i64, String, String) = tx.query_row(
        "SELECT revision,name,digest FROM graph_cache WHERE id=1",
        [],
        |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)),
    )?;
    let revision = storage::revision(tx)?;
    let file = location(path, &name)?;
    if saved > revision || saved < 0 || digest(&file)? != sha {
        return Err(Error::InvalidQuery);
    }
    let db = Connection::open_with_flags(file, OpenFlags::SQLITE_OPEN_READ_ONLY)?;
    db.execute_batch("PRAGMA trusted_schema=OFF; PRAGMA mmap_size=268435456; BEGIN;")?;
    let limit: u64 = db.query_row("PRAGMA mmap_size", [], |row| row.get(0))?;
    if limit == 0 {
        return Err(Error::InvalidQuery);
    }
    let (nodes, out, inc) = db.query_row(
        "SELECT ids,forward,reverse FROM layout WHERE format=? AND revision=?",
        [FORMAT, saved],
        |r| Ok((unpack(r.get(0)?)?, unpack(r.get(1)?)?, unpack(r.get(2)?)?)),
    )?;
    if nodes.windows(2).any(|w| w[0] >= w[1])
        || out.last() != inc.last()
        || [&out, &inc]
            .iter()
            .any(|v| v.len() != nodes.len() + 1 || v[0] != 0 || v.windows(2).any(|w| w[0] > w[1]))
    {
        return Err(Error::InvalidQuery);
    }
    let edges = *out.last().ok_or(Error::InvalidQuery)? as usize;
    let blocks = edges.div_ceil(PAGE) * 2;
    let last_len = edges.checked_sub(1).map_or(0, |i| (i % PAGE + 1) * 12);
    let valid:bool=db.query_row(
        "SELECT count(*)=?1 AND NOT EXISTS(
            SELECT 1 FROM blocks WHERE id<0 OR id>=?1 OR length(data)<>CASE WHEN id>=?1-2 THEN ?2 ELSE ?3 END
         ) FROM blocks",params![blocks,last_len,PAGE*12],|r|r.get(0))?;
    if !valid {
        return Err(Error::InvalidQuery);
    }
    let pages = Arc::new(Pages {
        limit,
        reader: Mutex::new(Reader {
            db,
            recent: [None, None],
        }),
    });
    let mut graph = Graph::new(
        revision,
        Base {
            nodes,
            outgoing: Adjacency {
                offsets: out,
                entries: Entries::File(pages.clone(), Direction::Outgoing),
            },
            incoming: Adjacency {
                offsets: inc,
                entries: Entries::File(pages, Direction::Incoming),
            },
        },
    );
    let touched = tx
        .prepare("SELECT node,inbound FROM graph_dirty")?
        .query_map([], |r| {
            Ok((
                if r.get::<_, bool>(1)? {
                    Direction::Incoming
                } else {
                    Direction::Outgoing
                },
                r.get(0)?,
            ))
        })?
        .collect::<Result<Vec<_>>>()?;
    graph.overlay = Arc::new(storage::read_rows(tx, touched)?);
    Ok(graph)
}

impl Store {
    /// Build from the authoritative database, then atomically change the
    /// manifest and clear all dirty marks in the same transaction.
    pub fn checkpoint(&mut self) -> Result<()> {
        let path = self.path.as_deref().ok_or(Error::InvalidQuery)?;
        let parent = path.parent().ok_or(Error::InvalidQuery)?;
        let tx = self.db.transaction()?;
        if storage::revision(&tx)? != self.graph.revision {
            return Err(Error::QueryReturnedNoRows);
        }
        let old = tx
            .query_row("SELECT name,digest FROM graph_cache WHERE id=1", [], |r| {
                Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?))
            })
            .optional()?;
        let name = nonce().map_err(bad)?;
        let file = location(path, &name)?;
        let tmp = tempfile::NamedTempFile::new_in(parent).map_err(bad)?;
        write(tmp.path(), &storage::load(&tx)?)?;
        let sha = digest(tmp.path())?;
        tmp.persist_noclobber(&file).map_err(bad)?;
        let next = (|| {
            tx.execute(
                "INSERT OR REPLACE INTO graph_cache VALUES(1,?,?,?)",
                params![self.graph.revision, name, sha],
            )?;
            tx.execute("DELETE FROM graph_dirty", [])?;
            let next = restore(&tx, path)?;
            tx.commit()?;
            Ok::<_, Error>(next)
        })();
        self.graph = next.inspect_err(|_| {
            let _ = fs::remove_file(&file);
        })?;
        // Open readers pin the previous inode. Never unlink a foreign file.
        if let Some((name, sha)) = old
            && let Ok(old) = location(path, &name)
            && digest(&old).is_ok_and(|s| s == sha)
        {
            let _ = fs::remove_file(old);
        }
        Ok(())
    }
}
