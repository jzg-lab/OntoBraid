//! Local, versioned graph. Graph and Store are trusted infrastructure. An
//! agent must use the scoped kernel, never a raw graph or a client-supplied grant.
use rusqlite::Result;
use std::{
    borrow::Cow,
    collections::{BTreeMap, HashSet},
    sync::Arc,
};

mod governance;
pub use governance::*;
#[cfg(feature = "resources")]
mod handoff;
mod journal;
#[cfg(feature = "resources")]
pub use handoff::{ReadCheck, Registration, Selection};
mod kernel;
mod knowledge;
pub use knowledge::{KnowledgeChange, KnowledgeCheck, KnowledgeResult};
mod levels;
pub use levels::RankedLevel;
mod model;
mod query;
mod snapshot;
mod storage;
mod tool;
pub use journal::*;
pub use kernel::{Fault, Kernel, Outcome, Preview};
pub use model::*;
pub use query::*;
pub use storage::{Change, Store};
pub use tool::{READ_TOOL_DESCRIPTIONS_ZH, Reply, Request};
#[cfg(test)]
mod scenarios;
#[cfg(test)]
mod tests;

#[derive(
    Clone, Copy, Debug, Eq, Ord, PartialEq, PartialOrd, serde::Serialize, serde::Deserialize,
)]
#[serde(rename_all = "snake_case")]
pub enum Direction {
    Outgoing,
    Incoming,
}

/// Sort order is shared by SQLite, the packed files and the in-memory index.
#[derive(Clone, Copy, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub struct Neighbor {
    pub kind: u32,
    pub node: u32,
    pub relation: u32,
}

enum Entries {
    Memory(Box<[Neighbor]>),
    File(Arc<snapshot::Pages>, Direction),
}

struct Adjacency {
    offsets: Box<[u32]>,
    entries: Entries,
}

fn filtered(all: &[Neighbor], kind: Option<u32>) -> &[Neighbor] {
    match kind {
        None => all,
        Some(k) => {
            let lo = all.partition_point(|edge| edge.kind < k);
            let hi = all.partition_point(|edge| edge.kind <= k);
            &all[lo..hi]
        }
    }
}

struct Base {
    nodes: Box<[u32]>,
    outgoing: Adjacency,
    incoming: Adjacency,
}

type Rows = BTreeMap<(Direction, u32), Arc<[Neighbor]>>;

/// A pinned topology. Rows in the overlay *replace* entire rows of the base,
/// including an empty row after the last incident relation was removed.
#[derive(Clone)]
pub struct Graph {
    revision: i64,
    base: Arc<Base>,
    overlay: Arc<Rows>,
}

#[derive(Debug, PartialEq, Eq)]
pub struct Reach {
    /// Breadth-first discovery order, including the starting node.
    pub nodes: Vec<u32>,
    pub scanned: usize,
    /// At least one matching entry remained when the scan budget ran out.
    pub truncated: bool,
}

impl Graph {
    fn new(revision: i64, base: Base) -> Self {
        Self {
            revision,
            base: Arc::new(base),
            overlay: Arc::default(),
        }
    }
    pub fn revision(&self) -> i64 {
        self.revision
    }
    pub fn overlay_rows(&self) -> usize {
        self.overlay.len()
    }
    /// SQLite's effective mapping limit in bytes. None denotes a memory index.
    pub fn mapping_limit(&self) -> Option<u64> {
        match &self.base.outgoing.entries {
            Entries::Memory(_) => None,
            Entries::File(pages, _) => Some(pages.limit),
        }
    }

    /// None means unknown ID. An isolated node has an empty slice. File errors
    /// are surfaced separately: losing a page cannot mean losing a dependency.
    pub fn neighbors(
        &self,
        node: u32,
        direction: Direction,
        kind: Option<u32>,
    ) -> Result<Option<Cow<'_, [Neighbor]>>> {
        self.window(node, direction, kind, 0, usize::MAX)
    }

    fn window(
        &self,
        node: u32,
        direction: Direction,
        kind: Option<u32>,
        skip: usize,
        limit: usize,
    ) -> Result<Option<Cow<'_, [Neighbor]>>> {
        let row = if let Some(row) = self.overlay.get(&(direction, node)) {
            row.as_ref()
        } else {
            let Ok(slot) = self.base.nodes.binary_search(&node) else {
                return Ok(None);
            };
            let index = match direction {
                Direction::Outgoing => &self.base.outgoing,
                Direction::Incoming => &self.base.incoming,
            };
            let start = index.offsets[slot] as usize;
            let end = index.offsets[slot + 1] as usize;
            match &index.entries {
                Entries::Memory(entries) => &entries[start..end],
                Entries::File(pages, dir) => {
                    return pages
                        .window(*dir, start..end, kind, skip, limit)
                        .map(|v| Some(Cow::Owned(v)));
                }
            }
        };
        let row = filtered(row, kind);
        let row = &row[skip.min(row.len())..];
        Ok(Some(Cow::Borrowed(&row[..row.len().min(limit)])))
    }

    /// Fixed direction and optional kind for every hop. No path-dependent rules.
    pub fn reachable(
        &self,
        start: u32,
        direction: Direction,
        kind: Option<u32>,
        budget: usize,
    ) -> Result<Option<Reach>> {
        let mut seen = HashSet::from([start]);
        let mut result = Reach {
            nodes: vec![start],
            scanned: 0,
            truncated: false,
        };
        let mut cursor = 0;
        while cursor < result.nodes.len() {
            let node = result.nodes[cursor];
            cursor += 1;
            // Read at most one extra item to distinguish exact exhaustion.
            let limit = (budget - result.scanned).saturating_add(1);
            let Some(row) = self.window(node, direction, kind, 0, limit)? else {
                return if node == start {
                    Ok(None)
                } else {
                    Err(rusqlite::Error::InvalidQuery)
                };
            };
            for edge in row.iter() {
                if result.scanned == budget {
                    result.truncated = true;
                    return Ok(Some(result));
                }
                result.scanned += 1;
                if seen.insert(edge.node) {
                    result.nodes.push(edge.node);
                }
            }
        }
        Ok(Some(result))
    }
}
