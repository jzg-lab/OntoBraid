//! Local laboratory only. No production identities, policy grants, or device calls.
//! Four physical representations share the same breadth-first walk.
use oh_my_brain::cognition::{Change, Direction, Store};
use rusqlite::{Connection, params};
use serde::{Deserialize, Serialize};
use std::collections::{HashMap, HashSet};
use std::io;
use std::time::Instant;

type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
type Edge = [u32; 4]; // provenance ID, subject, relation type, object
type Row = (u32, u32); // provenance ID and next entity
type PathEdges = Vec<[u32; 2]>; // distance and provenance ID

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Input {
    nodes: u32,
    edges: Vec<Edge>,
    queries: Vec<[u32; 3]>, // root, depth, 0 forward or 1 reverse
    #[serde(default)]
    replacements: Vec<Edge>, // same ID, new tuple
    repeats: usize,
    methods: Vec<String>,
}

trait Index {
    fn visit(&self, at: u32, reverse: bool, out: &mut Vec<Row>) -> Result<()>;
    fn replace(&mut self, changes: &[Edge]) -> Result<()>;
}

struct Csr(Store);
fn connect([relation, source, kind, target]: Edge) -> Change {
    Change::Connect {
        relation,
        source,
        kind,
        target,
    }
}
impl Csr {
    fn new(data: &Input) -> Result<Self> {
        let mut store = Store::open(":memory:")?;
        let init = (1..=data.nodes)
            .map(Change::AddNode)
            .chain(data.edges.iter().copied().map(connect))
            .collect::<Vec<_>>();
        store.apply(0, &init)?;
        Ok(Self(store))
    }
}
impl Index for Csr {
    fn visit(&self, at: u32, reverse: bool, out: &mut Vec<Row>) -> Result<()> {
        let direction = if reverse {
            Direction::Incoming
        } else {
            Direction::Outgoing
        };
        let ns = self
            .0
            .graph()
            .neighbors(at, direction, None)?
            .ok_or("unknown node")?;
        out.extend(ns.iter().map(|x| (x.relation, x.node)));
        Ok(())
    }
    fn replace(&mut self, changes: &[Edge]) -> Result<()> {
        let edits = changes
            .iter()
            .flat_map(|&e| [Change::Disconnect(e[0]), connect(e)])
            .collect::<Vec<_>>();
        self.0.apply(self.0.graph().revision(), &edits)?;
        Ok(())
    }
}

struct Table(Connection);
impl Table {
    fn new(data: &Input) -> Result<Self> {
        let mut db = Connection::open_in_memory()?;
        db.execute_batch("CREATE TABLE edge(id INTEGER PRIMARY KEY,src INTEGER,kind INTEGER,dst INTEGER);
            CREATE INDEX forward ON edge(src,kind,dst); CREATE INDEX reverse ON edge(dst,kind,src);")?;
        let tx = db.transaction()?;
        {
            let mut insert = tx.prepare("INSERT INTO edge VALUES(?1,?2,?3,?4)")?;
            for &edge in &data.edges {
                insert.execute(edge)?;
            }
        }
        tx.commit()?;
        Ok(Self(db))
    }
}
impl Index for Table {
    fn visit(&self, at: u32, reverse: bool, out: &mut Vec<Row>) -> Result<()> {
        let sql = if reverse {
            "SELECT id,src FROM edge WHERE dst=?1"
        } else {
            "SELECT id,dst FROM edge WHERE src=?1"
        };
        let mut stmt = self.0.prepare_cached(sql)?;
        let mut rows = stmt.query([at])?;
        while let Some(r) = rows.next()? {
            out.push((r.get(0)?, r.get(1)?));
        }
        Ok(())
    }
    fn replace(&mut self, changes: &[Edge]) -> Result<()> {
        let tx = self.0.transaction()?;
        for &[id, s, k, t] in changes {
            if tx.execute(
                "UPDATE edge SET src=?1,kind=?2,dst=?3 WHERE id=?4",
                params![s, k, t, id],
            )? != 1
            {
                return Err("unknown edge".into());
            }
        }
        tx.commit()?;
        Ok(())
    }
}

struct Keys {
    idx: HashMap<(u32, bool), Vec<Row>>,
    data: HashMap<u32, Edge>,
}
impl Keys {
    fn new(data: &Input) -> Self {
        let mut this = Self {
            idx: HashMap::new(),
            data: HashMap::new(),
        };
        for &e in &data.edges {
            this.put(e);
        }
        this
    }
    fn put(&mut self, e: Edge) {
        let [id, s, _, t] = e;
        self.idx.entry((s, false)).or_default().push((id, t));
        self.idx.entry((t, true)).or_default().push((id, s));
        self.data.insert(id, e);
    }
}
impl Index for Keys {
    fn visit(&self, at: u32, reverse: bool, out: &mut Vec<Row>) -> Result<()> {
        if let Some(v) = self.idx.get(&(at, reverse)) {
            out.extend_from_slice(v);
        }
        Ok(())
    }
    fn replace(&mut self, changes: &[Edge]) -> Result<()> {
        for &e in changes {
            let [id, s, _, t] = self.data[&e[0]];
            for k in [(s, false), (t, true)] {
                self.idx.get_mut(&k).unwrap().retain(|&(v, _)| v != id);
            }
            self.put(e);
        }
        Ok(())
    }
}

struct Scan(Vec<Edge>);
impl Index for Scan {
    fn visit(&self, at: u32, reverse: bool, out: &mut Vec<Row>) -> Result<()> {
        let (a, b) = if reverse { (3, 1) } else { (1, 3) };
        out.extend(self.0.iter().filter(|e| e[a] == at).map(|e| (e[0], e[b])));
        Ok(())
    }
    fn replace(&mut self, changes: &[Edge]) -> Result<()> {
        for &e in changes {
            *self
                .0
                .iter_mut()
                .find(|a| a[0] == e[0])
                .ok_or("unknown id")? = e;
        }
        Ok(())
    }
}

fn walk(index: &dyn Index, [root, depth, dir]: [u32; 3]) -> Result<PathEdges> {
    let mut seen = HashSet::from([root]);
    let mut layer = vec![root];
    let mut results = vec![];
    let mut hits = vec![];
    for step in 1..=depth {
        hits.clear();
        for at in layer.drain(..) {
            index.visit(at, dir == 1, &mut hits)?;
        }
        if hits.is_empty() {
            break;
        }
        hits.sort_unstable();
        for &(id, target) in &hits {
            results.push([step, id]);
            if seen.insert(target) {
                layer.push(target);
            }
        }
    }
    Ok(results)
}
fn query(index: &dyn Index, data: &Input) -> Result<Vec<PathEdges>> {
    data.queries.iter().map(|&q| walk(index, q)).collect()
}

#[derive(Serialize)]
struct Timing {
    build_ns: u128,
    warm_ns: Vec<u128>,
    update_ns: Option<u128>,
    after_ns: Vec<u128>,
}
#[derive(Serialize)]
struct Report {
    paths: Vec<PathEdges>,
    after: Vec<PathEdges>,
    timings: HashMap<String, Timing>,
}
fn timed(idx: &dyn Index, data: &Input) -> Result<(Vec<PathEdges>, Vec<u128>)> {
    let example = query(idx, data)?;
    let mut times = vec![];
    for _ in 0..data.repeats {
        let start = Instant::now();
        let vals = query(idx, data)?;
        times.push(start.elapsed().as_nanos());
        if vals != example {
            return Err("nondeterministic query".into());
        }
    }
    Ok((example, times))
}
fn main() -> Result<()> {
    let data: Input = serde_json::from_reader(io::stdin().lock())?;
    let valid = |v| v > 0 && v <= data.nodes;
    let ids = data.edges.iter().map(|e| e[0]).collect::<HashSet<_>>();
    if data.methods.is_empty()
        || data.queries.is_empty()
        || ids.len() != data.edges.len()
        || data
            .queries
            .iter()
            .any(|&[r, d, v]| !valid(r) || d > 64 || v > 1)
        || data
            .edges
            .iter()
            .chain(&data.replacements)
            .any(|e| !valid(e[1]) || !valid(e[3]) || !ids.contains(&e[0]))
    {
        return Err("invalid workload".into());
    }
    let mut report = Report {
        paths: vec![],
        after: vec![],
        timings: HashMap::new(),
    };
    for method in &data.methods {
        let start = Instant::now();
        let mut index: Box<dyn Index> = match method.as_str() {
            "csr" => Box::new(Csr::new(&data)?),
            "sql" => Box::new(Table::new(&data)?),
            "keys" => Box::new(Keys::new(&data)),
            "scan" => Box::new(Scan(data.edges.clone())),
            _ => return Err("unknown method".into()),
        };
        let build_ns = start.elapsed().as_nanos();
        let (paths, warm_ns) = timed(index.as_ref(), &data)?;
        let (update_ns, (after, after_ns)) = if data.replacements.is_empty() {
            (None, (vec![], vec![]))
        } else {
            let start = Instant::now();
            index.replace(&data.replacements)?;
            (
                Some(start.elapsed().as_nanos()),
                timed(index.as_ref(), &data)?,
            )
        };
        if report.timings.is_empty() {
            report.paths = paths;
            report.after = after;
        } else if paths != report.paths || after != report.after {
            return Err("path sets differ".into());
        }
        if report
            .timings
            .insert(
                method.clone(),
                Timing {
                    build_ns,
                    warm_ns,
                    update_ns,
                    after_ns,
                },
            )
            .is_some()
        {
            return Err("repeated method".into());
        }
    }
    serde_json::to_writer(io::stdout().lock(), &report)?;
    Ok(())
}
