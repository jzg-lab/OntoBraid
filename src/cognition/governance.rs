//! Host-only incremental discovery. No registry, model, or reviewer entry point
//! is deserializable as a front-end request. The model never supplies edits.
use super::{journal::review_access, kernel::*, model::*, storage};
use rusqlite::{Connection, OptionalExtension, Transaction, params};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};

#[path = "organization.rs"]
mod organization;
pub use organization::*;
#[path = "interpret.rs"]
mod interpret;
pub use interpret::*;

pub(super) fn initialize(tx: &Connection) -> Outcome<()> {
    tx.execute_batch("
        CREATE TABLE IF NOT EXISTS cognition_feed(
          source TEXT PRIMARY KEY, sequence INTEGER NOT NULL, observed INTEGER NOT NULL, digest TEXT NOT NULL
        ) STRICT;
        CREATE TABLE IF NOT EXISTS cognition_registered(
          object INTEGER PRIMARY KEY, source TEXT NOT NULL, observed INTEGER NOT NULL, until INTEGER NOT NULL
        ) STRICT;
        CREATE TABLE IF NOT EXISTS cognition_generated(
          k TEXT PRIMARY KEY, origin TEXT NOT NULL, revision INTEGER NOT NULL
        ) STRICT;
        CREATE TABLE IF NOT EXISTS cognition_readings(
          k TEXT PRIMARY KEY, revision INTEGER NOT NULL, observed INTEGER NOT NULL,
          until INTEGER NOT NULL, source TEXT NOT NULL
        ) STRICT;
        CREATE TABLE IF NOT EXISTS cognition_placement(
          object INTEGER PRIMARY KEY, generation INTEGER NOT NULL, pending INTEGER NOT NULL,
          result TEXT, note TEXT
        ) STRICT;
        CREATE INDEX IF NOT EXISTS pending_placements ON cognition_placement(pending,object);
        CREATE TABLE IF NOT EXISTS cognition_identity(
          object INTEGER PRIMARY KEY, digest TEXT NOT NULL
        ) STRICT;
        CREATE TABLE IF NOT EXISTS cognition_category(
          object INTEGER NOT NULL, name TEXT NOT NULL, PRIMARY KEY(object,name)
        ) STRICT;
        CREATE TABLE IF NOT EXISTS cognition_definition(
          signature TEXT NOT NULL, object INTEGER NOT NULL, PRIMARY KEY(signature,object)
        ) STRICT;
        CREATE TABLE IF NOT EXISTS cognition_support(
          signature TEXT NOT NULL, object INTEGER NOT NULL,
          PRIMARY KEY(signature,object)
        ) STRICT;
        CREATE INDEX IF NOT EXISTS support_by_object ON cognition_support(object);
        CREATE TABLE IF NOT EXISTS cognition_topics(
          signature TEXT PRIMARY KEY, concept INTEGER, pending INTEGER NOT NULL, generation INTEGER NOT NULL,
          outcome TEXT, note TEXT
        ) STRICT;
        CREATE INDEX IF NOT EXISTS pending_topics ON cognition_topics(pending,generation DESC,signature);
        CREATE INDEX IF NOT EXISTS concept_names ON cognition_fact(json_extract(body,'$.fact.name'))
            WHERE tag='object' AND json_extract(body,'$.fact.class')='concept';
        CREATE TABLE IF NOT EXISTS cognition_symbols(
          symbol TEXT PRIMARY KEY, id INTEGER UNIQUE NOT NULL
        ) STRICT;
        CREATE TABLE IF NOT EXISTS cognition_reviews(
          id INTEGER PRIMARY KEY, task TEXT NOT NULL, actor TEXT NOT NULL, at INTEGER NOT NULL,
          signature TEXT NOT NULL, revision INTEGER NOT NULL, outcome TEXT NOT NULL, note TEXT NOT NULL
        ) STRICT;
        CREATE INDEX IF NOT EXISTS reviewed_signature ON cognition_reviews(signature);
    ")?;
    // Build the signature index once for workspaces predating discovery.
    if tx.query_row(
        "SELECT NOT EXISTS(SELECT 1 FROM cognition_definition)",
        [],
        |r| r.get::<_, bool>(0),
    )? {
        let mut definitions = tx.prepare("SELECT body FROM cognition_fact WHERE tag='define'")?;
        for item in definitions.query_map([], |r| r.get::<_, String>(0))? {
            index_definition(tx, &decode::<Document>(&item?)?.fact, true)?;
        }
    }
    Ok(())
}

pub(super) fn index_definition(db: &Connection, f: &Fact, insert: bool) -> Outcome<()> {
    if let Fact::Define {
        object,
        field,
        definition,
    } = f
    {
        db.execute(
            if insert {
                "INSERT OR IGNORE INTO cognition_definition VALUES(?,?)"
            } else {
                "DELETE FROM cognition_definition WHERE signature=? AND object=?"
            },
            params![encode(&(field, definition))?, object],
        )?;
    }
    Ok(())
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Property {
    pub field: String,
    pub definition: Definition,
    /// No reading is distinct from a reading of zero. It still documents an
    /// applicable schema, e.g. a rented server with no known bill yet.
    pub value: Option<serde_json::Value>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Asset {
    pub id: Id,
    pub kind: String,
    pub name: String,
    #[serde(default)]
    pub collections: Vec<String>,
    /// A source's explicit replacement of its independent category statements.
    /// Omission leaves them unchanged. An empty list withdraws the statements.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub categories: Option<Vec<String>>,
    #[serde(default)]
    pub properties: Vec<Property>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Inventory {
    pub source: String,
    pub sequence: i64,
    pub observed: i64,
    pub until: i64,
    pub assets: Vec<Asset>,
    /// Stable source-assigned references for current, explicitly registered
    /// connections only. Execution receipts are ingested separately.
    #[serde(default)]
    pub links: Vec<Fact>,
}

#[derive(Debug, Serialize)]
pub struct Discovery {
    pub at: Stamp,
    pub applied: usize,
    pub duplicate: bool,
    pub retained: Vec<Key>,
}

fn authorized(policy: &Policy) -> Outcome<()> {
    review_access(policy)?;
    if !policy.write || policy.editable.is_some() {
        return Err(Fault::Denied);
    }
    Ok(())
}

// Keep a weak model's copied placeholders out of the graph. This is a
// syntactic safeguard, not evidence that a plausible proposal is correct.
fn explanation(reason: &str, check: &str) -> bool {
    label(reason)
        && label(check)
        && reason != check
        && !matches!(
            reason.trim(),
            "原因" | "依据" | "用途" | "判断依据" | "定义概念"
        )
        && !matches!(check.trim(), "例子" | "检验例子" | "检查")
}

fn symbol(db: &Connection, name: &str) -> Outcome<Option<Id>> {
    Ok(db
        .query_row(
            "SELECT id FROM cognition_symbols WHERE symbol=?",
            [name],
            |r| r.get(0),
        )
        .optional()?)
}

pub(super) struct Build<'a> {
    db: &'a Connection,
    reserved: BTreeSet<Id>,
    edits: BTreeMap<Key, Fact>,
    removals: BTreeMap<Key, String>,
    retained: BTreeSet<Key>,
    origin: String,
    next: Id,
}
impl<'a> Build<'a> {
    pub(super) fn new(db: &'a Connection, origin: String) -> Outcome<Self> {
        let next = db.query_row(
            "SELECT coalesce(min(id)-1,4294967295) FROM cognition_symbols",
            [],
            |r| r.get(0),
        )?;
        Ok(Self {
            db,
            origin,
            reserved: BTreeSet::new(),
            edits: BTreeMap::new(),
            removals: BTreeMap::new(),
            retained: BTreeSet::new(),
            next,
        })
    }

    pub(super) fn allocate(&mut self, tag: String) -> Outcome<Id> {
        if let Some(id) = symbol(self.db, &tag)? {
            return Ok(id);
        }
        loop {
            let id = self.next;
            self.next = id.checked_sub(1).ok_or(Fault::Conflict)?;
            if self.reserved.contains(&id) {
                continue;
            }
            let occupied:bool=self.db.query_row(
                "SELECT EXISTS(SELECT 1 FROM graph_node WHERE id=?1) OR EXISTS(SELECT 1 FROM graph_edge WHERE id=?1)
                OR EXISTS(SELECT 1 FROM cognition_fact WHERE tag='agreement' AND owner=?1)",[id],|r|r.get(0))?;
            if !occupied {
                self.db.execute(
                    "INSERT INTO cognition_symbols VALUES(?,?)",
                    params![tag, id],
                )?;
                return Ok(id);
            }
        }
    }

    /// Keep a newer manual value (including a deliberate removal). A registry
    /// refresh must not silently repurpose an existing relation identifier.
    fn offer(&mut self, mut f: Fact) -> Outcome<()> {
        let key = f.key();
        if let Some(prior) = self.edits.get(&key) {
            return if prior == &f {
                Ok(())
            } else {
                Err(Fault::Conflict)
            };
        }
        let current = fetch(self.db, &key)?;
        if let Some(ref d) = current {
            // Inventory summaries carry no aliases. A matched owner alias is
            // neither a request to clear it nor a conflicting registration.
            if let (
                Fact::Object { aliases, .. },
                Fact::Object {
                    class: Class::Entity(_),
                    aliases: names,
                    ..
                },
            ) = (&d.fact, &mut f)
            {
                names.clone_from(aliases);
            }
            if d.fact == f {
                return Ok(());
            }
            if let (Fact::Object { class: old, .. }, Fact::Object { class: new, .. }) =
                (&d.fact, &f)
                && old != new
            {
                return Err(Fault::Conflict);
            }
            let managed:bool=self.db.query_row("SELECT EXISTS(SELECT 1 FROM cognition_generated WHERE k=? AND origin=? AND revision=?)",
                params![key.encode(),self.origin,d.revision],|r|r.get(0))?;
            if !managed
                || !matches!(
                    f,
                    Fact::Attribute { .. }
                        | Fact::Object {
                            class: Class::Entity(_),
                            ..
                        }
                )
            {
                self.retained.insert(key);
                return Ok(());
            }
        } else if self.db.query_row(
            "SELECT EXISTS(SELECT 1 FROM cognition_history h WHERE h.k=?1)
             AND NOT EXISTS(SELECT 1 FROM cognition_generated g WHERE g.k=?1 AND g.origin=?2
             AND g.revision=(SELECT max(revision) FROM cognition_history h WHERE h.k=g.k))",
            params![key.encode(), self.origin],
            |r| r.get::<_, bool>(0),
        )? {
            self.retained.insert(key);
            return Ok(());
        }
        self.edits.insert(key, f);
        Ok(())
    }

    // A change of schema or category may retire a *generated* association. Never remove
    // an explicit membership or a newer manual correction, even with the same ID.
    fn retire(&mut self, key: Key, origin: &str) -> Outcome<()> {
        let Some(doc) = fetch(self.db, &key)? else {
            return Ok(());
        };
        if self.db.query_row("SELECT EXISTS(SELECT 1 FROM cognition_generated WHERE k=? AND origin=? AND revision=?)",
            params![key.encode(),origin,doc.revision],|r|r.get::<_,bool>(0))? {
            self.removals.insert(key,origin.into());
        }else{
            self.retained.insert(key);
        }
        Ok(())
    }

    fn connect(&mut self, source: Id, kind: Kind, target: Id) -> Outcome<()> {
        let found: bool = self.db.query_row(
            "SELECT EXISTS(SELECT 1 FROM graph_edge WHERE source=? AND kind=? AND target=?)",
            params![source, kind.code(), target],
            |r| r.get(0),
        )?;
        if !found {
            let id = self.allocate(encode(&("edge", source, &kind, target))?)?;
            self.offer(Fact::link(id, source, kind, target))?;
        }
        Ok(())
    }

    fn replace_categories(&mut self, id: Id, names: &[String]) -> Outcome<bool> {
        let previous = self
            .db
            .prepare_cached("SELECT name FROM cognition_category WHERE object=?")?
            .query_map([id], |r| r.get::<_, String>(0))?
            .collect::<rusqlite::Result<BTreeSet<_>>>()?;
        let current = names.iter().cloned().collect::<BTreeSet<_>>();
        if current == previous {
            return Ok(false);
        }
        if !previous.is_subset(&current) {
            let mut links = self
                .db
                .prepare_cached("SELECT id,target FROM graph_edge WHERE source=? AND kind=?")?;
            for row in links.query_map(params![id, Kind::ConceptOf.code()], |r| {
                Ok((r.get::<_, Id>(0)?, r.get::<_, Id>(1)?))
            })? {
                let (link, target) = row?;
                let name = object(self.db, target)?.name;
                if previous.contains(&name) && !current.contains(&name) {
                    self.retire(Key::Link(link), "governance")?;
                }
            }
        }
        self.db
            .execute("DELETE FROM cognition_category WHERE object=?", [id])?;
        for name in current {
            self.db.execute(
                "INSERT INTO cognition_category VALUES(?,?)",
                params![id, name],
            )?;
        }
        Ok(true)
    }

    fn layer(&mut self, id: Id, kind: &str) -> Outcome<()> {
        const STACK: [(&str, &str); 4] = [
            ("hardware", "硬件与设备"),
            ("services", "软件与服务"),
            ("data", "数据与副本"),
            ("projects", "业务与项目"),
        ];
        let (stack, order): (&[(&str, &str)], i32) = match kind {
            "device" => (&STACK[..1], 0),
            "service" => (&STACK[..2], 0),
            "replica" | "database" | "data" => (&STACK[..3], 0),
            "project" => (&STACK, 0),
            "person" | "team" | "group" => (&[("organization", "组织与分工")], 1),
            _ => {
                // Only a new, unclassified resource gets the fallback placement.
                // Replaying the registry must never reinsert it after curation.
                let fresh = self.db.execute(
                    "INSERT OR IGNORE INTO cognition_placement VALUES(?,1,1,NULL,NULL)",
                    [id],
                )?;
                if fresh == 0 {
                    return Ok(());
                }
                (&[("resources", "其他资源")], 2)
            }
        };
        let mut parent: Option<String> = None;
        for &(key, name) in stack {
            let level = Key::Level(key.into());
            if !self.edits.contains_key(&level) && fetch(self.db, &level)?.is_none() {
                self.offer(Fact::Level {
                    level: Level {
                        id: key.into(),
                        name: name.into(),
                        description: String::new(),
                        parents: parent.iter().cloned().collect(),
                        order,
                    },
                })?;
                if self.retained.contains(&level) {
                    // A user deleted this default level. Do not recreate it via
                    // an uncatalogued placement, nor attach a child to a ghost.
                    if key == stack.last().unwrap().0 {
                        return Ok(());
                    }
                    continue;
                }
            }
            parent = Some(key.into());
        }
        self.offer(Fact::Layer {
            object: id,
            layer: parent.ok_or(Fault::Conflict)?,
        })
    }

    fn stage(
        self,
        k: &Kernel,
        tx: &Transaction<'_>,
        ctx: &Context<'_>,
        at: Stamp,
        evidence: String,
    ) -> Outcome<Staged> {
        let mut report = Discovery {
            at: at.clone(),
            applied: self.edits.len() + self.removals.len(),
            duplicate: false,
            retained: self.retained.into_iter().collect(),
        };
        if report.applied == 0 {
            return Ok((report, None));
        }
        let batch = Batch {
            at,
            evidence,
            changes: self
                .edits
                .into_values()
                .map(Edit::Put)
                .chain(self.removals.keys().cloned().map(Edit::Remove))
                .collect(),
        };
        let (stamp, update) = k.stage_batch(tx, ctx, &batch, false)?;
        for e in &batch.changes {
            tx.execute(
                "INSERT OR REPLACE INTO cognition_generated VALUES(?,?,?)",
                params![
                    e.key().encode(),
                    self.removals.get(&e.key()).unwrap_or(&self.origin),
                    stamp.revision
                ],
            )?;
        }
        report.at = stamp;
        Ok((report, Some((update, batch))))
    }
}
type Staged = (Discovery, Option<(storage::Update, Batch)>);

impl Kernel {
    /// Ingest an authenticated registry delta. Absence from a delta is never
    /// evidence of deletion. Per-asset schemas replace earlier discovery hints.
    pub fn discover(&mut self, ctx: &Context<'_>, inventory: &Inventory) -> Outcome<Discovery> {
        use crate::support::hex;
        use ring::digest::{SHA256, digest};
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        authorized(&p)?;
        let inv = inventory;
        if !label(&inv.source)
            || inv.sequence < 1
            || inv.observed > ctx.now
            || inv.until <= ctx.now
            || inv.assets.len() > 4096
            || inv.links.len() > 8192
            || inv.assets.is_empty() && inv.links.is_empty()
        {
            return Err(Fault::Invalid("inventory"));
        }
        let hash = hex(digest(&SHA256, encode(inv)?.as_bytes()).as_ref());
        let prior = tx
            .query_row(
                "SELECT sequence,observed,digest FROM cognition_feed WHERE source=?",
                [&inv.source],
                |r| {
                    Ok((
                        r.get::<_, i64>(0)?,
                        r.get::<_, i64>(1)?,
                        r.get::<_, String>(2)?,
                    ))
                },
            )
            .optional()?;
        if let Some((seq, observed, previous)) = prior {
            if seq > inv.sequence || observed > inv.observed {
                return Err(Fault::Stale);
            }
            if seq == inv.sequence {
                if hash != previous {
                    return Err(Fault::Conflict);
                }
                return Ok(Discovery {
                    at,
                    applied: 0,
                    duplicate: true,
                    retained: vec![],
                });
            }
        }
        let mut builder = Build::new(&tx, format!("registry/{}", inv.source))?;
        let mut readings = Vec::new();
        let mut changed = BTreeSet::new();
        for a in &inv.assets {
            if !builder.reserved.insert(a.id)
                || a.properties.len() > 128
                || a.collections.len() > 32
                || a.categories
                    .as_ref()
                    .is_some_and(|names| names.len() > 32 || names.iter().any(|name| !label(name)))
                || !label(&a.name)
                || !label(&a.kind)
            {
                return Err(Fault::Invalid("resource"));
            }
        }
        let mut relations = BTreeSet::new();
        for f in &inv.links {
            let Fact::Link {
                id,
                kind: Kind::HasCopy | Kind::HostedOn | Kind::Requires | Kind::Relay | Kind::Builds,
                ..
            } = f
            else {
                return Err(Fault::Invalid("registry link"));
            };
            if !relations.insert(*id)
                || tx.query_row(
                    "SELECT EXISTS(SELECT 1 FROM cognition_symbols WHERE id=?)",
                    [id],
                    |r| r.get::<_, bool>(0),
                )?
            {
                return Err(Fault::Conflict);
            }
            builder.reserved.insert(*id);
        }
        for a in &inv.assets {
            let prior = tx
                .query_row(
                    "SELECT source,observed,until FROM cognition_registered WHERE object=?",
                    [a.id],
                    |r| {
                        Ok((
                            r.get::<_, String>(0)?,
                            r.get::<_, i64>(1)?,
                            r.get::<_, i64>(2)?,
                        ))
                    },
                )
                .optional()?;
            let fingerprint = hex(digest(&SHA256, encode(a)?.as_bytes()).as_ref());
            if prior.is_none()
                && let Some(Document {
                    fact: Fact::Object { class, name, .. },
                    ..
                }) = fetch(&tx, &Key::Object(a.id))?
                && (class != Class::Entity(a.kind.clone()) || name != a.name)
            {
                // A source must reconcile a collision before attaching new
                // memberships, columns or relations to an existing identity.
                return Err(Fault::Conflict);
            }
            if let Some((source, observed, _)) = &prior {
                if *source != inv.source {
                    return Err(Fault::Conflict);
                }
                if *observed > inv.observed {
                    return Err(Fault::Stale);
                }
                if *observed==inv.observed && tx.query_row(
                    "SELECT EXISTS(SELECT 1 FROM cognition_identity WHERE object=? AND digest<>?)",
                    params![a.id,fingerprint],|r|r.get::<_,bool>(0))?{
                    return Err(Fault::Conflict)
                }
            }
            tx.execute(
                "INSERT OR REPLACE INTO cognition_identity VALUES(?,?)",
                params![a.id, fingerprint],
            )?;
            builder.offer(Fact::object(a.id, Class::Entity(a.kind.clone()), &a.name))?;
            builder.layer(a.id, &a.kind)?;
            if prior
                .as_ref()
                .is_some_and(|(_, _, until)| *until <= ctx.now)
            {
                revisit(&tx, a.id)?;
            }
            for collection in &a.collections {
                if !label(collection) {
                    return Err(Fault::Invalid("collection"));
                }
                let group = builder.allocate(encode(&("collection", &inv.source, collection))?)?;
                builder.offer(Fact::object(group, Class::Group, collection))?;
                builder.layer(group, "group")?;
                builder.connect(group, Kind::Member, a.id)?;
            }
            let mut signatures = BTreeSet::new();
            let mut fields = BTreeSet::new();
            for prop in &a.properties {
                let d = &prop.definition;
                if !fields.insert(&prop.field)
                    || !label(&prop.field)
                    || !label(&d.meaning)
                    || !d.unit.as_deref().is_none_or(label)
                {
                    return Err(Fault::Invalid("property"));
                }
                if let Some(value) = &prop.value {
                    if !d.format.accepts(value) {
                        return Err(Fault::Invalid("reading type"));
                    }
                    let reading = Fact::Attribute {
                        object: a.id,
                        field: prop.field.clone(),
                        unit: d.unit.clone(),
                        value: value.clone(),
                    };
                    builder.offer(reading.clone())?;
                    readings.push(reading);
                } else {
                    builder.retire(
                        Key::Attribute(a.id, prop.field.clone()),
                        &format!("registry/{}", inv.source),
                    )?;
                }
                signatures.insert(encode(&(&prop.field, d))?);
            }
            let old = tx
                .prepare_cached("SELECT signature FROM cognition_support WHERE object=?")?
                .query_map([a.id], |r| r.get::<_, String>(0))?
                .collect::<rusqlite::Result<BTreeSet<_>>>()?;
            for previous in old.difference(&signatures) {
                // Omission only removes a discovery hint. A new definition for
                // the same field is positive evidence of a schema change.
                let (key, _): (String, Definition) = decode(previous)?;
                if fields.contains(&key) {
                    let prior_target = tx
                        .query_row(
                            "SELECT concept FROM cognition_topics WHERE signature=?",
                            [previous],
                            |r| r.get::<_, Option<Id>>(0),
                        )
                        .optional()?
                        .flatten();
                    if let Some(target) = prior_target
                        && applicable(&tx, previous, target)?
                        && let Some(link) =
                            symbol(&tx, &encode(&("edge", a.id, Kind::ConceptOf, target))?)?
                    {
                        builder.retire(Key::Link(link), "governance")?;
                    }
                }
            }
            if let Some(names) = &a.categories
                && builder.replace_categories(a.id, names)?
            {
                changed.extend(signatures.iter().cloned());
            }
            changed.extend(old.symmetric_difference(&signatures).cloned());
            if old != signatures {
                revisit(&tx, a.id)?
            }
            if prior.is_some_and(|(_, _, until)| until <= ctx.now) {
                changed.extend(signatures.iter().cloned())
            }
            tx.execute("DELETE FROM cognition_support WHERE object=?", [a.id])?;
            for signature in signatures {
                tx.execute(
                    "INSERT INTO cognition_support VALUES(?,?)",
                    params![signature, a.id],
                )?;
            }
            tx.execute(
                "INSERT OR REPLACE INTO cognition_registered VALUES(?,?,?,?)",
                params![a.id, inv.source, inv.observed, inv.until],
            )?;
        }
        for f in &inv.links {
            builder.offer(f.clone())?;
            if builder.edits.contains_key(&f.key()) {
                for object in f.objects() {
                    revisit(&tx, object)?
                }
            }
        }
        for s in changed {
            tx.execute(
                "INSERT INTO cognition_topics VALUES(?,NULL,1,1,NULL,NULL)
                ON CONFLICT(signature) DO UPDATE SET pending=1,generation=generation+1",
                [s],
            )?;
        }
        tx.execute(
            "INSERT OR REPLACE INTO cognition_feed VALUES(?,?,?,?)",
            params![inv.source, inv.sequence, inv.observed, hash],
        )?;
        let (report, staged) = builder.stage(
            self,
            &tx,
            ctx,
            at,
            format!("{} #{}", inv.source, inv.sequence),
        )?;
        for reading in readings {
            let key = reading.key();
            if let Some(doc) = fetch(&tx, &key)?
                && doc.fact == reading
            {
                // Validity belongs to this specific generated revision. A
                // later edit by a human cannot inherit its expiry or origin.
                tx.execute("INSERT OR REPLACE INTO cognition_readings
                    SELECT k,revision,?1,?2,?3 FROM cognition_generated WHERE k=?4 AND revision=?5 AND origin=?6",
                    params![inv.observed,inv.until,format!("{} #{}",inv.source,inv.sequence),key.encode(),
                        doc.revision,format!("registry/{}",inv.source)])?;
            }
        }
        tx.commit()?;
        if let Some((update, batch)) = staged {
            self.publish(update, &batch)
        }
        Ok(report)
    }
}

/// A model receives at most a small, authorized sample. It cannot provide
/// target IDs, evidence, attribute values, grants, or a runnable tool script.
#[derive(Debug, Serialize, Clone)]
pub struct Topic {
    pub field: String,
    pub definition: Definition,
    pub examples: Vec<Example>,
    pub existing: Vec<Example>,
    /// Bounded cues for the displayed examples only. Not a list of members.
    pub declared: BTreeMap<Id, Vec<String>>,
    pub distinct: usize,
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Example {
    pub id: Id,
    pub name: String,
    pub kind: String,
}
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "action", rename_all = "snake_case", deny_unknown_fields)]
pub enum Advice {
    Define {
        name: String,
        reason: String,
        check: String,
    },
    Reuse {
        id: Id,
        reason: String,
    },
    Defer {
        reason: String,
    },
    Keep {
        reason: String,
    },
    Inspect {
        object: Id,
    },
}

#[derive(Debug, Serialize)]
pub struct Resolution {
    pub field: String,
    pub result: String,
    pub concept: Option<Id>,
    pub changed: usize,
    pub note: String,
}

#[derive(Debug, Default, Serialize)]
pub struct Governance {
    pub outcomes: Vec<Resolution>,
    pub placements: Vec<Arrangement>,
    pub calls: usize,
    pub pending: usize,
}

#[derive(Debug, Clone, Copy)]
pub struct Limits {
    pub minimum: usize,
    pub topics: usize,
    pub calls: usize,
}
impl Default for Limits {
    fn default() -> Self {
        Self {
            minimum: 5,
            topics: 8,
            calls: 8,
        }
    }
}

#[derive(Debug, Serialize, Clone)]
pub struct Inspection {
    pub object: Id,
    pub fields: Vec<String>,
    pub concepts: Vec<String>,
}

#[derive(Debug, Serialize, Clone)]
pub struct Brief {
    pub topic: Topic,
    pub inspection: Option<Inspection>,
}

pub trait Curator {
    fn consider(&mut self, brief: &Brief) -> Outcome<Advice>;
    fn interpret(&mut self, _brief: &PatternBrief) -> Outcome<PatternAdvice> {
        Err(Fault::Invalid("no pattern reviewer"))
    }
    fn place(&mut self, _brief: &PlacementBrief) -> Outcome<PlacementAdvice> {
        Ok(PlacementAdvice::Defer {
            reason: "本轮未配置实体分层判断".into(),
        })
    }
}

impl<F: FnMut(&Brief) -> Outcome<Advice>> Curator for F {
    fn consider(&mut self, brief: &Brief) -> Outcome<Advice> {
        self(brief)
    }
}

struct Candidate {
    at: Stamp,
    generation: i64,
    signature: String,
    topic: Topic,
    members: Vec<Id>,
    bound: Option<Id>,
    until: i64,
}

fn object(db: &Connection, id: Id) -> Outcome<Example> {
    let Some(Document {
        fact: Fact::Object { name, class, .. },
        ..
    }) = fetch(db, &Key::Object(id))?
    else {
        return Err(Fault::Conflict);
    };
    let kind = match class {
        Class::Concept => "concept".into(),
        Class::Group => "group".into(),
        Class::Entity(k) => k,
    };
    Ok(Example { id, name, kind })
}

fn applicable(db: &Connection, signature: &str, id: Id) -> Outcome<bool> {
    let mut defs =
        db.prepare_cached("SELECT body FROM cognition_fact WHERE tag='define' AND owner=?")?;
    let mut rows = defs.query([id])?;
    let Some(row) = rows.next()? else {
        return Ok(false);
    };
    let Fact::Define {
        field, definition, ..
    } = decode::<Document>(&row.get::<_, String>(0)?)?.fact
    else {
        return Err(Fault::Conflict);
    };
    Ok(rows.next()?.is_none() && encode(&(field, definition))? == signature)
}

impl Kernel {
    fn candidate(&self, ctx: &Context<'_>, signature: String) -> Outcome<Option<Candidate>> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        authorized(&p)?;
        let Some((generation, bound)) = tx
            .query_row(
                "SELECT generation,concept FROM cognition_topics WHERE signature=? AND pending=1",
                [&signature],
                |r| Ok((r.get::<_, i64>(0)?, r.get::<_, Option<Id>>(1)?)),
            )
            .optional()?
        else {
            return Ok(None);
        };
        let (field, definition): (String, Definition) = decode(&signature)?;
        let mut members = vec![];
        let mut examples = vec![];
        let mut until = p.until;
        let mut stmt=tx.prepare("SELECT s.object,r.until FROM cognition_support s JOIN cognition_registered r ON s.object=r.object
            WHERE s.signature=?1 AND r.observed<=?2 AND r.until>?2 ORDER BY s.object LIMIT 8193")?;
        for row in stmt.query_map(params![signature, ctx.now], |r| {
            Ok((r.get::<_, Id>(0)?, r.get::<_, i64>(1)?))
        })? {
            let (id, end) = row?;
            members.push(id);
            until = until.min(end);
            if examples.len() < 8 {
                examples.push(object(&tx, id)?);
            }
        }
        let mut existing = vec![];
        let mut stmt = tx.prepare(
            "SELECT object FROM cognition_definition WHERE signature=?1 ORDER BY object=?2 DESC,object",
        )?;
        for id in stmt.query_map(params![signature, bound], |r| r.get::<_, Id>(0))? {
            let id = id?;
            if applicable(&tx, &signature, id)?
                && let Some(Document {
                    fact:
                        Fact::Object {
                            class: Class::Concept,
                            ..
                        },
                    ..
                }) = fetch(&tx, &Key::Object(id))?
            {
                existing.push(object(&tx, id)?);
                if existing.len() == 8 {
                    break;
                }
            }
        }
        let mut declared = BTreeMap::new();
        let mut categories =
            tx.prepare("SELECT name FROM cognition_category WHERE object=? ORDER BY name LIMIT 4")?;
        for example in &examples {
            let names = categories
                .query_map([example.id], |r| r.get::<_, String>(0))?
                .collect::<rusqlite::Result<Vec<_>>>()?;
            if !names.is_empty() {
                declared.insert(example.id, names);
            }
        }
        let topic = Topic {
            declared,
            field,
            definition,
            examples,
            existing,
            distinct: members.len(),
        };
        Ok(Some(Candidate {
            at,
            generation,
            signature,
            topic,
            members,
            bound,
            until,
        }))
    }

    fn inspect_topic(
        &self,
        ctx: &Context<'_>,
        candidate: &Candidate,
        id: Id,
    ) -> Outcome<Inspection> {
        if !candidate.topic.examples.iter().any(|e| e.id == id) {
            return Err(Fault::Denied);
        }
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        authorized(&p)?;
        if at != candidate.at {
            return Err(Fault::Stale);
        }
        let mut fields = vec![];
        let mut stmt = tx.prepare(
            "SELECT signature FROM cognition_support WHERE object=? ORDER BY signature LIMIT 16",
        )?;
        for row in stmt.query_map([id], |r| r.get::<_, String>(0))? {
            fields.push(decode::<(String, Definition)>(&row?)?.0)
        }
        let mut concepts = vec![];
        let mut stmt = tx.prepare(
            "SELECT id,target FROM graph_edge WHERE source=? AND kind=? ORDER BY target LIMIT 16",
        )?;
        for row in stmt.query_map(params![id, Kind::ConceptOf.code()], |r| {
            Ok((r.get::<_, Id>(0)?, r.get::<_, Id>(1)?))
        })? {
            let (link, target) = row?;
            if fetch(&tx, &Key::Link(link))?.is_some_and(|d| d.fact.live(ctx.now)) {
                concepts.push(object(&tx, target)?.name);
            }
        }
        Ok(Inspection {
            object: id,
            fields,
            concepts,
        })
    }

    fn resolve(
        &mut self,
        ctx: &Context<'_>,
        candidate: Candidate,
        decision: Advice,
        minimum: usize,
    ) -> Outcome<Resolution> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        authorized(&p)?;
        if at != candidate.at || ctx.now >= candidate.until {
            return Err(Fault::Stale);
        }
        let sig = &candidate.signature;
        let mut build = Build::new(&tx, "governance".into())?;
        let topic = candidate.topic;
        // A reusable definition says nothing about the class of a particular
        // device. Intersect live support with an independent declaration. The
        // model cannot supply a list of members, even outside its small sample.
        let name = match &decision {
            Advice::Define { name, .. } => Some(name.as_str()),
            Advice::Reuse { id, .. } => Some(
                topic
                    .existing
                    .iter()
                    .find(|e| e.id == *id)
                    .ok_or(Fault::Denied)?
                    .name
                    .as_str(),
            ),
            _ => None,
        };
        let mut members = vec![];
        if let Some(name) = name {
            let mut stmt =
                tx.prepare("SELECT 1 FROM cognition_category WHERE object=? AND name=?")?;
            for id in candidate.members {
                if stmt.exists(params![id, name])? {
                    members.push(id);
                }
            }
        }
        let (result, note, concept) =
            match decision {
                Advice::Define { ref name, .. }
                    if topic.examples.iter().any(|e| {
                        e.kind.eq_ignore_ascii_case(name.trim()) || e.name == name.trim()
                    }) || matches!(
                        name.trim(),
                        "设备" | "个人" | "项目" | "资源" | "实体" | "概念"
                    ) =>
                {
                    (
                        "unknown",
                        "名称重复了既有对象或类型，保留原有字段".into(),
                        None,
                    )
                }
                Advice::Define {
                    ref name,
                    ref reason,
                    ref check,
                } if name.trim().eq_ignore_ascii_case(topic.field.trim())
                    || !explanation(reason, check) =>
                {
                    ("unknown", "概念没有与字段区分开，或依据不足".into(), None)
                }
                Advice::Define { ref name, .. }
                    if !label(name) || !topic.existing.is_empty() || candidate.bound.is_some() =>
                {
                    return Err(Fault::Invalid("concept proposal"));
                }
                Advice::Define {
                    name,
                    reason,
                    check,
                } if members.len() < minimum => (
                    "proposed",
                    format!(
                        "候选「{name}」有 {} 项独立归属依据，暂留原字段。{reason} · {check}",
                        members.len()
                    ),
                    None,
                ),
                Advice::Define {
                    name,
                    reason,
                    check,
                } => {
                    let mut stmt = tx.prepare(
                        "SELECT body FROM cognition_fact WHERE tag='object'
                    AND json_extract(body,'$.fact.class')='concept'",
                    )?;
                    for row in stmt.query_map([], |r| r.get::<_, String>(0))? {
                        if let Fact::Object {
                            class: Class::Concept,
                            name: other,
                            aliases,
                            ..
                        } = decode::<Document>(&row?)?.fact
                            && (name == other || aliases.contains(&name))
                        {
                            return Err(Fault::Conflict);
                        }
                    }
                    let id = build.allocate(encode(&("concept", sig))?)?;
                    build.offer(Fact::object(id, Class::Concept, name))?;
                    build.offer(Fact::Define {
                        object: id,
                        field: topic.field.clone(),
                        definition: topic.definition.clone(),
                    })?;
                    ("defined", format!("{reason} · {check}"), Some(id))
                }
                Advice::Reuse { id, reason } => {
                    if !label(&reason)
                        || !topic.existing.iter().any(|e| e.id == id)
                        || !applicable(&tx, sig, id)?
                        || candidate.bound.is_some_and(|x| x != id)
                    {
                        return Err(Fault::Denied);
                    }
                    if members.is_empty() {
                        ("kept", "字段定义相同，缺少独立的成员归属依据".into(), None)
                    } else {
                        ("reused", reason, Some(id))
                    }
                }
                Advice::Keep { reason } if label(&reason) => ("kept", reason, None),
                Advice::Defer { reason } if label(&reason) => ("unknown", reason, None),
                _ => return Err(Fault::Invalid("governance decision")),
            };
        if let Some(id) = concept {
            for member in members {
                build.connect(member, Kind::ConceptOf, id)?;
            }
        }
        // If a user has removed an inferred link, never restore it on refresh.
        let (changes, stage) = build.stage(
            self,
            &tx,
            ctx,
            at,
            format!("schema #{}", candidate.generation),
        )?;
        let outcome = if changes.retained.is_empty() {
            result
        } else {
            "manual_exception"
        };
        if tx.execute(
            "UPDATE cognition_topics SET concept=coalesce(?1,concept),pending=0,outcome=?2,note=?3
            WHERE signature=?4 AND generation=?5 AND pending=1",
            params![concept, outcome, note, sig, candidate.generation],
        )? != 1
        {
            return Err(Fault::Stale);
        }
        tx.execute("INSERT INTO cognition_reviews(task,actor,at,signature,revision,outcome,note) VALUES(?,?,?,?,?,?,?)",
            params![ctx.task,ctx.subject,ctx.now,sig,changes.at.revision,outcome,note])?;
        tx.commit()?;
        if let Some((update, batch)) = stage {
            self.publish(update, &batch)
        }
        Ok(Resolution {
            field: topic.field,
            result: outcome.into(),
            concept,
            changed: changes.applied,
            note,
        })
    }

    /// Run only dirty topics. No transaction or graph lock spans inference.
    /// The clock is re-read after each model turn to reject expired evidence.
    pub fn govern(
        &mut self,
        ctx: &Context<'_>,
        limits: Limits,
        mut now: impl FnMut() -> i64,
        curator: &mut impl Curator,
    ) -> Outcome<Governance> {
        if !(1..=8192).contains(&limits.minimum)
            || !(1..=64).contains(&limits.topics)
            || limits.calls > 128
        {
            return Err(Fault::Invalid("governance limits"));
        }
        let pending = {
            let tx = self.store.db.unchecked_transaction()?;
            authorized(&self.access(&tx, ctx)?.1)?;
            tx.prepare("SELECT signature FROM cognition_topics WHERE pending=1 ORDER BY generation DESC,signature LIMIT ?")?
                .query_map([limits.topics],|r|r.get::<_,String>(0))?.collect::<rusqlite::Result<Vec<_>>>()?
        };
        let mut report = Governance::default();
        let mut tick = ctx.clone();
        for signature in pending {
            tick.now = tick.now.max(now());
            let Some(candidate) = self.candidate(&tick, signature)? else {
                continue;
            };
            let t = &candidate.topic;
            let decision = if t.distinct > 8192 {
                Advice::Defer {
                    reason: "超出本轮核对范围".into(),
                }
            } else if let Some(known) = candidate.bound {
                if t.existing.iter().any(|e| e.id == known) {
                    Advice::Reuse {
                        id: known,
                        reason: "复用已采纳的定义，仅连接另有归属登记的实体".into(),
                    }
                } else {
                    Advice::Defer {
                        reason: "原概念定义已变化，保留当前图".into(),
                    }
                }
            } else if t.distinct == 0 || t.existing.is_empty() && t.distinct < limits.minimum {
                Advice::Keep {
                    reason: "保留各自的事实，新增概念依据不足".into(),
                }
            } else {
                if report.calls >= limits.calls {
                    continue;
                }
                report.calls += 1;
                let mut brief = Brief {
                    topic: t.clone(),
                    inspection: None,
                };
                let mut advice = curator.consider(&brief)?;
                tick.now = tick.now.max(now());
                if let Advice::Inspect { object } = advice {
                    if report.calls >= limits.calls {
                        continue;
                    }
                    if tick.now >= candidate.until {
                        return Err(Fault::Stale);
                    }
                    brief.inspection = Some(self.inspect_topic(&tick, &candidate, object)?);
                    report.calls += 1;
                    advice = curator.consider(&brief)?;
                    tick.now = tick.now.max(now());
                }
                advice
            };
            report
                .outcomes
                .push(self.resolve(&tick, candidate, decision, limits.minimum)?);
        }
        self.organize(&mut tick, limits, &mut now, curator, &mut report)?;
        report.pending = self.store.db.query_row(
            "SELECT (SELECT count(*) FROM cognition_topics WHERE pending=1)
                    +(SELECT count(*) FROM cognition_placement WHERE pending=1)",
            [],
            |r| r.get(0),
        )?;
        Ok(report)
    }
}

#[derive(Debug, Serialize)]
pub struct DecisionRecord {
    pub at: i64,
    pub revision: i64,
    pub task: String,
    pub actor: String,
    pub subject: String,
    pub result: String,
    pub note: String,
}

impl Kernel {
    /// Host-only audit. Deferred classifications are kept apart from facts.
    pub fn decisions(&self, ctx: &Context<'_>, limit: usize) -> Outcome<Vec<DecisionRecord>> {
        if !(1..=100).contains(&limit) {
            return Err(Fault::Invalid("decision count"));
        }
        let tx = self.store.db.unchecked_transaction()?;
        review_access(&self.access(&tx, ctx)?.1)?;
        let mut statement = tx.prepare(
            "SELECT at,revision,task,actor,signature,outcome,note
            FROM cognition_reviews ORDER BY id DESC LIMIT ?",
        )?;
        let mut rows = statement.query([limit])?;
        let mut records = Vec::new();
        while let Some(row) = rows.next()? {
            let raw = row.get::<_, String>(4)?;
            let subject = match decode::<(String, Id)>(&raw) {
                Ok((tag, id)) if tag == "placement" => object(&tx, id)?.name,
                _ if raw.starts_with("[\"task_check\",") => "任务复核 · 待核实".into(),
                _ => match decode::<(String, Definition)>(&raw) {
                    Ok((field, _)) => field,
                    Err(_) => pattern_subject(&raw)?,
                },
            };
            records.push(DecisionRecord {
                at: row.get(0)?,
                revision: row.get(1)?,
                task: row.get(2)?,
                actor: row.get(3)?,
                subject,
                result: row.get(5)?,
                note: row.get(6)?,
            });
        }
        Ok(records)
    }
}
