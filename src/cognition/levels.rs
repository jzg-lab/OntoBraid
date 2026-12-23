use super::{kernel::*, model::*};
use rusqlite::Connection;
use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet, VecDeque};

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct RankedLevel {
    pub level: Level,
    /// Length of the longest path from a root. Parallel levels may share a rank.
    pub depth: usize,
}

pub(super) fn catalog(db: &Connection) -> Outcome<BTreeMap<String, Level>> {
    let mut stmt = db.prepare_cached("SELECT body FROM cognition_fact WHERE tag='level'")?;
    let mut levels = BTreeMap::new();
    for row in stmt.query_map([], |r| r.get::<_, String>(0))? {
        let Fact::Level { level } = decode::<Document>(&row?)?.fact else {
            return Err(Fault::Conflict);
        };
        levels.insert(level.id.clone(), level);
    }
    Ok(levels)
}

pub(super) fn rank(levels: BTreeMap<String, Level>) -> Outcome<Vec<RankedLevel>> {
    let mut pending: BTreeMap<&str, usize> = BTreeMap::new();
    let mut children: BTreeMap<&str, Vec<&str>> = BTreeMap::new();
    let mut next = VecDeque::new();
    let mut depths = BTreeMap::new();
    for level in levels.values() {
        pending.insert(&level.id, level.parents.len());
        if level.parents.is_empty() {
            next.push_back(level.id.as_str());
        }
        for parent in &level.parents {
            if !levels.contains_key(parent) {
                return Err(Fault::Invalid("missing parent level"));
            }
            children.entry(parent).or_default().push(&level.id);
        }
    }
    let mut result = Vec::new();
    while let Some(id) = next.pop_front() {
        let depth = *depths.get(id).unwrap_or(&0);
        result.push(RankedLevel {
            level: levels[id].clone(),
            depth,
        });
        for &child in children.get(id).into_iter().flatten() {
            let d = depths.entry(child).or_insert(0);
            *d = (*d).max(depth + 1);
            let remaining = pending.get_mut(child).ok_or(Fault::Conflict)?;
            *remaining -= 1;
            if *remaining == 0 {
                next.push_back(child)
            }
        }
    }
    if result.len() != levels.len() {
        return Err(Fault::Invalid("level cycle"));
    }
    result.sort_by(|a, b| {
        (a.depth, a.level.order, &a.level.id).cmp(&(b.depth, b.level.order, &b.level.id))
    });
    Ok(result)
}

// Old databases used plain layer names. Uncatalogued legacy placements remain
// readable as roots. Explicit parents and removals are checked on the final batch.
pub(super) fn validate(db: &Connection, changes: &[Edit]) -> Outcome<()> {
    if !changes.iter().any(|e| {
        matches!(
            e,
            Edit::Put(Fact::Level { .. }) | Edit::Remove(Key::Level(_))
        )
    }) {
        return Ok(());
    }
    rank(catalog(db)?)?;
    let removed: BTreeSet<_> = changes
        .iter()
        .filter_map(|e| match e {
            Edit::Remove(Key::Level(id)) => Some(id),
            _ => None,
        })
        .collect();
    if !removed.is_empty() {
        let mut stmt = db.prepare("SELECT body FROM cognition_fact WHERE tag='layer'")?;
        for row in stmt.query_map([], |r| r.get::<_, String>(0))? {
            if let Fact::Layer { layer, .. } = decode::<Document>(&row?)?.fact
                && removed.contains(&layer)
            {
                return Err(Fault::Invalid("level still occupied"));
            }
        }
    }
    Ok(())
}

pub(super) fn selected(
    db: &Connection,
    p: &Policy,
    ids: BTreeSet<String>,
) -> Outcome<Vec<RankedLevel>> {
    let mut pending: VecDeque<_> = ids.into_iter().collect();
    let mut levels = BTreeMap::new();
    while let Some(id) = pending.pop_front() {
        if levels.contains_key(&id) {
            continue;
        }
        let level = if p.full_topology()
            && let Some(Document {
                fact: Fact::Level { level },
                ..
            }) = fetch(db, &Key::Level(id.clone()))?
        {
            pending.extend(level.parents.iter().cloned());
            level
        } else {
            Level {
                id: id.clone(),
                name: id.clone(),
                description: String::new(),
                parents: vec![],
                order: 0,
            }
        };
        levels.insert(id, level);
    }
    rank(levels)
}
