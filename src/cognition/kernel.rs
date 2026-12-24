//! One dedicated SQLite database per workspace. Host APIs install policy
//! and observations. Only requests, references and batches cross the agent boundary.
use super::{Change, Store, model::*, storage};
use crate::support::{nonce, valid_id};
use rusqlite::{Connection, OptionalExtension, Transaction, params};
use serde::{Serialize, de::DeserializeOwned};
use std::{
    collections::{BTreeSet, HashMap},
    fmt,
    path::Path,
};

#[derive(Debug)]
pub enum Fault {
    Denied,
    Stale,
    Invalid(&'static str),
    Confirmation,
    Conflict,
    Storage(rusqlite::Error),
    Encoding(serde_json::Error),
}
impl fmt::Display for Fault {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{self:?}")
    }
}
impl std::error::Error for Fault {}
impl From<rusqlite::Error> for Fault {
    fn from(e: rusqlite::Error) -> Self {
        Self::Storage(e)
    }
}
impl From<serde_json::Error> for Fault {
    fn from(e: serde_json::Error) -> Self {
        Self::Encoding(e)
    }
}
pub type Outcome<T> = Result<T, Fault>;

pub(super) fn encode<T: Serialize + ?Sized>(value: &T) -> Outcome<String> {
    Ok(serde_json::to_string(value)?)
}
pub(super) fn decode<T: DeserializeOwned>(raw: &str) -> Outcome<T> {
    Ok(serde_json::from_str(raw)?)
}
pub(super) fn label(s: &str) -> bool {
    !s.trim().is_empty() && s.len() <= 256 && !s.chars().any(char::is_control)
}

pub struct Kernel {
    pub(super) store: Store,
    pub(super) cursors: std::collections::BTreeMap<String, super::query::Continuation>,
    pub(super) guards: HashMap<Id, Guard>,
    pub(super) patterns: super::query::PatternCache,
    workspace: String,
}

/// Only expiring and user-defined predicates need metadata during a deep
/// search. Keep the common case entirely in the compact numeric topology.
pub(super) type Guard = (Option<i64>, Option<String>);

pub(super) fn guard(fact: &Fact) -> Option<Guard> {
    if let Fact::Link { kind, until, .. } = fact {
        let name = if let Kind::Related(s) = kind {
            Some(s.clone())
        } else {
            None
        };
        if until.is_some() || name.is_some() {
            return Some((*until, name));
        }
    }
    None
}

impl Kernel {
    pub fn open(path: impl AsRef<Path>) -> Outcome<Self> {
        let mut store = Store::initialize(path.as_ref(), true, true)?;
        let tx = store.db.transaction()?;
        tx.execute_batch("
            CREATE TABLE IF NOT EXISTS cognition_workspace(
                id INTEGER PRIMARY KEY CHECK(id=1), token TEXT NOT NULL, format INTEGER NOT NULL
            ) STRICT;
            CREATE TABLE IF NOT EXISTS cognition_policy(
                subject TEXT PRIMARY KEY, version INTEGER NOT NULL, body TEXT NOT NULL
            ) STRICT;
            CREATE TABLE IF NOT EXISTS cognition_learner(
                subject TEXT PRIMARY KEY, version INTEGER NOT NULL
            ) STRICT;
            CREATE TABLE IF NOT EXISTS cognition_fact(
                k TEXT PRIMARY KEY, tag TEXT NOT NULL, owner INTEGER NOT NULL, body TEXT NOT NULL
            ) STRICT;
            CREATE INDEX IF NOT EXISTS by_owner ON cognition_fact(tag,owner);
            CREATE TABLE IF NOT EXISTS cognition_guard(
                id INTEGER PRIMARY KEY, until INTEGER, predicate TEXT
            ) STRICT;
            CREATE TABLE IF NOT EXISTS cognition_party(
                object INTEGER NOT NULL, agreement INTEGER NOT NULL, PRIMARY KEY(object,agreement)
            ) STRICT;
            CREATE INDEX IF NOT EXISTS by_agreement ON cognition_party(agreement);
            CREATE TABLE IF NOT EXISTS cognition_history(
                revision INTEGER NOT NULL, task TEXT NOT NULL, actor TEXT NOT NULL, at INTEGER NOT NULL,
                k TEXT NOT NULL, delta TEXT NOT NULL, PRIMARY KEY(revision,k)
            ) STRICT;
            CREATE INDEX IF NOT EXISTS by_task ON cognition_history(task,revision);
            CREATE INDEX IF NOT EXISTS by_fact ON cognition_history(k,revision);
            CREATE INDEX IF NOT EXISTS recent_links ON cognition_history(revision,k)
                WHERE json_type(k,'$.link')='integer';
            CREATE TABLE IF NOT EXISTS cognition_trace(
                seq INTEGER PRIMARY KEY, task TEXT NOT NULL, actor TEXT NOT NULL,
                revision INTEGER NOT NULL, at INTEGER NOT NULL, event TEXT NOT NULL, receipt TEXT UNIQUE
            ) STRICT;
            CREATE INDEX IF NOT EXISTS trace_task ON cognition_trace(task,seq);
            CREATE INDEX IF NOT EXISTS trace_receipts ON cognition_trace(task) WHERE receipt IS NOT NULL;
            CREATE INDEX IF NOT EXISTS trace_single_link ON cognition_trace(
                json_extract(event,'$.execution.inspected[0].link'),seq DESC
            ) WHERE receipt IS NOT NULL AND json_array_length(event,'$.execution.inspected')=1;
            CREATE INDEX IF NOT EXISTS trace_dispatch_scope ON cognition_trace(
                json_extract(event,'$.tool.result.use_scope'),seq DESC
            ) WHERE json_extract(event,'$.tool.name')='dispatch';
            CREATE TABLE IF NOT EXISTS cognition_task(
                task TEXT PRIMARY KEY, actor TEXT NOT NULL, policy INTEGER NOT NULL,
                started INTEGER NOT NULL, ended INTEGER, state TEXT NOT NULL, review TEXT
            ) STRICT;
            CREATE INDEX IF NOT EXISTS recent_tasks ON cognition_task(started DESC);
            CREATE TABLE IF NOT EXISTS cognition_reserved_link(
                subject TEXT NOT NULL, version INTEGER NOT NULL, k TEXT NOT NULL,
                fact TEXT NOT NULL, PRIMARY KEY(subject,version,k)
            ) STRICT;
            CREATE TABLE IF NOT EXISTS cognition_observation(
                k TEXT PRIMARY KEY, observed INTEGER NOT NULL, body TEXT NOT NULL
            ) STRICT;
            CREATE TABLE IF NOT EXISTS cognition_dispute(
                k TEXT PRIMARY KEY, observed INTEGER NOT NULL, alternative TEXT NOT NULL
            ) STRICT;
            CREATE TABLE IF NOT EXISTS cognition_coverage(
                node INTEGER PRIMARY KEY, revision INTEGER NOT NULL, at INTEGER NOT NULL, until INTEGER NOT NULL, evidence TEXT NOT NULL
            ) STRICT;
        ")?;
        super::governance::initialize(&tx)?;
        let workspace = tx
            .query_row(
                "SELECT token FROM cognition_workspace WHERE id=1 AND format=1",
                [],
                |r| r.get(0),
            )
            .optional()?;
        let workspace = match workspace {
            Some(token) => token,
            None => {
                if storage::revision(&tx)? != 0 {
                    return Err(Fault::Invalid("nonempty unmanaged graph"));
                }
                let token = nonce().map_err(|_| Fault::Invalid("workspace identity"))?;
                tx.execute("INSERT INTO cognition_workspace VALUES(1,?1,1)", [&token])?;
                token
            }
        };
        let guards = tx
            .prepare("SELECT id,until,predicate FROM cognition_guard")?
            .query_map([], |r| Ok((r.get(0)?, (r.get(1)?, r.get(2)?))))?
            .collect::<rusqlite::Result<HashMap<_, _>>>()?;
        tx.commit()?;
        Ok(Self {
            store,
            guards,
            workspace,
            cursors: Default::default(),
            patterns: Default::default(),
        })
    }

    /// Host only. Revoke by installing a newer, empty scope or one already expired.
    pub fn install(&mut self, p: &Policy) -> Outcome<()> {
        self.install_access(p, false)
    }

    /// Host only. Grant structured knowledge edits for this policy version.
    /// The ordinary policy remains read-only, including for dispatch/apply.
    pub fn install_learner(&mut self, p: &Policy) -> Outcome<()> {
        if p.write || p.audit || p.confirm || !p.full_topology() || !p.wiki || p.fields.is_some() {
            return Err(Fault::Denied);
        }
        self.install_access(p, true)
    }

    fn install_access(&mut self, p: &Policy, learner: bool) -> Outcome<()> {
        if !valid_id(&p.subject) || p.version <= 0 || p.issued >= p.until {
            return Err(Fault::Invalid("policy"));
        }
        let tx = self.store.db.transaction()?;
        let changed = tx.execute(
            "INSERT INTO cognition_policy VALUES(?,?,?)
            ON CONFLICT(subject) DO UPDATE SET version=excluded.version,body=excluded.body
            WHERE excluded.version>cognition_policy.version",
            params![p.subject, p.version, encode(p)?],
        )?;
        if changed != 1 {
            return Err(Fault::Stale);
        }
        if learner {
            tx.execute(
                "INSERT OR REPLACE INTO cognition_learner VALUES(?,?)",
                params![p.subject, p.version],
            )?;
        } else {
            tx.execute(
                "DELETE FROM cognition_learner WHERE subject=?",
                [&p.subject],
            )?;
        }
        tx.commit()?;
        Ok(())
    }
    pub fn checkpoint(&mut self) -> Outcome<()> {
        Ok(self.store.checkpoint()?)
    }

    /// The host may preauthorize one exact new link for a restricted writer.
    /// The link ID alone never permits choosing endpoints or a predicate.
    pub fn reserve_link(&self, ctx: &Context<'_>, fact: &Fact) -> Outcome<()> {
        let tx = self.store.db.unchecked_transaction()?;
        let (_, p) = self.access(&tx, ctx)?;
        let key = fact.key();
        if !p.write
            || !matches!(fact, Fact::Link { .. })
            || !p.allows(fact)
            || !p.editable.as_ref().is_some_and(|s| s.contains(&key))
        {
            return Err(Fault::Denied);
        }
        validate(&tx, fact, ctx.now)?;
        tx.execute(
            "INSERT INTO cognition_reserved_link VALUES(?,?,?,?)",
            params![p.subject, p.version, key.encode(), encode(fact)?],
        )?;
        tx.commit()?;
        Ok(())
    }
    pub fn mapping_limit(&self) -> Option<u64> {
        self.store.graph.mapping_limit()
    }

    pub fn stamp(&self, ctx: &Context<'_>) -> Outcome<Stamp> {
        let tx = self.store.db.unchecked_transaction()?;
        Ok(self.access(&tx, ctx)?.0)
    }
    pub(super) fn access(&self, db: &Connection, ctx: &Context<'_>) -> Outcome<(Stamp, Policy)> {
        if !valid_id(ctx.task) || !valid_id(ctx.subject) {
            return Err(Fault::Denied);
        }
        let p: Policy = decode(
            &db.query_row(
                "SELECT body FROM cognition_policy WHERE subject=?1",
                [ctx.subject],
                |r| r.get::<_, String>(0),
            )
            .optional()?
            .ok_or(Fault::Denied)?,
        )?;
        if p.subject != ctx.subject || ctx.now < p.issued || ctx.now >= p.until {
            return Err(Fault::Denied);
        }
        let revision = storage::revision(db)?;
        if revision != self.store.graph.revision() {
            return Err(Fault::Stale);
        }
        Ok((
            Stamp {
                workspace: self.workspace.clone(),
                subject: p.subject.clone(),
                policy: p.version,
                revision,
            },
            p,
        ))
    }
}

pub(super) fn fetch(db: &Connection, key: &Key) -> Outcome<Option<Document>> {
    db.prepare_cached("SELECT body FROM cognition_fact WHERE k=?1")?
        .query_row([key.encode()], |r| r.get::<_, String>(0))
        .optional()?
        .map(|s| decode(&s))
        .transpose()
}
fn class(db: &Connection, id: Id) -> Outcome<Class> {
    match fetch(db, &Key::Object(id))?.map(|d| d.fact) {
        Some(Fact::Object { class, .. }) => Ok(class),
        _ => Err(Fault::Invalid("missing object")),
    }
}

fn validate(db: &Connection, f: &Fact, now: i64) -> Outcome<()> {
    use Fact::*;
    let valid = match f {
        Level { level } => {
            label(&level.id)
                && label(&level.name)
                && (level.description.is_empty() || label(&level.description))
                && level.parents.len() <= 64
                && level.parents.iter().all(|id| label(id))
                && level.parents.iter().collect::<BTreeSet<_>>().len() == level.parents.len()
        }
        Object {
            name,
            aliases,
            class,
            ..
        } => {
            label(name)
                && aliases.len() <= 64
                && aliases.iter().all(|s| label(s))
                && !matches!(class,Class::Entity(t) if !label(t))
        }
        Link {
            source,
            kind,
            target,
            ..
        } => {
            kind.allowed(&class(db, *source)?, &class(db, *target)?)
                && !matches!(kind,Kind::Related(s) if !label(s))
                && f.live(now)
        }
        Layer { object, layer } => label(layer) && class(db, *object)? != Class::Concept,
        Define {
            object,
            field,
            definition,
        } => {
            class(db, *object)? != Class::Group
                && label(field)
                && label(&definition.meaning)
                && definition.unit.as_deref().is_none_or(label)
        }
        Attribute {
            object,
            field,
            value,
            unit,
        } => {
            class(db, *object)?;
            label(field) && !value.is_null() && unit.as_deref().is_none_or(label)
        }
        Wiki { object, text } => {
            class(db, *object)?;
            !text.trim().is_empty()
        }
        Agreement {
            parties,
            meaning,
            condition,
            ..
        } => {
            let mut concepts = BTreeSet::new();
            let mut roles = BTreeSet::new();
            for party in parties {
                concepts.insert(class(db, party.object)? == Class::Concept);
                roles.insert((party.object, &party.role));
            }
            (2..=128).contains(&parties.len())
                && concepts.len() == 1
                && roles.len() == parties.len()
                && parties.iter().all(|p| label(&p.role))
                && label(meaning)
                && condition.as_deref().is_none_or(label)
        }
    };
    if valid && encode(f)?.len() <= 65536 {
        Ok(())
    } else {
        Err(Fault::Invalid("invalid fact or network boundary"))
    }
}

fn check_groups(tx: &Transaction<'_>, changes: &[Change]) -> Outcome<()> {
    let mut cycle=tx.prepare("WITH RECURSIVE children(id) AS (
            SELECT ?1 UNION SELECT target FROM graph_edge JOIN children ON graph_edge.source=children.id WHERE kind=?2
        ) SELECT EXISTS(SELECT 1 FROM children WHERE id=?3)")?;
    for change in changes {
        if let Change::Connect {
            source,
            target,
            kind,
            ..
        } = change
            && *kind == Kind::Member.code()
            && cycle.query_row([target, kind, source], |r| r.get::<_, bool>(0))?
        {
            return Err(Fault::Invalid("membership cycle"));
        }
    }
    Ok(())
}

#[derive(Debug, Serialize)]
pub struct Preview {
    pub changes: Vec<Delta>,
    pub needs_confirmation: bool,
}

impl Kernel {
    pub fn preview(&self, ctx: &Context<'_>, batch: &Batch) -> Outcome<Preview> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        let (mut plan, _) = prepare(&tx, &self.store.graph, ctx, batch, &at, &p)?;
        if !p.evidence {
            for d in &mut plan.changes {
                for doc in d.before.iter_mut().chain(&mut d.after) {
                    doc.evidence = None
                }
            }
        }
        tx.rollback()?;
        Ok(plan)
    }

    pub fn apply(&mut self, ctx: &Context<'_>, batch: &Batch) -> Outcome<Stamp> {
        self.commit(ctx, batch, false, |_| Ok(()))
    }
    /// Separate trusted host route, never dispatched from an assistant request.
    pub fn confirm(&mut self, ctx: &Context<'_>, batch: &Batch) -> Outcome<Stamp> {
        self.commit(ctx, batch, true, |_| Ok(()))
    }
    /// Trusted resource hosts only. Write host-owned rows after the batch passes
    /// the same policy checks as apply/confirm. Errors roll back both writes.
    /// The callback must not end the transaction or modify engine tables.
    /// Never expose this hook, SQL, or the confirmation flag to agent tools.
    #[cfg(feature = "resources")]
    pub fn commit_with(
        &mut self,
        ctx: &Context<'_>,
        batch: &Batch,
        confirmed: bool,
        write: impl FnOnce(&Transaction<'_>) -> Outcome<()>,
    ) -> Outcome<Stamp> {
        self.commit(ctx, batch, confirmed, write)
    }

    fn commit(
        &mut self,
        ctx: &Context<'_>,
        batch: &Batch,
        confirmed: bool,
        write: impl FnOnce(&Transaction<'_>) -> Outcome<()>,
    ) -> Outcome<Stamp> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, update) = self.stage_batch(&tx, ctx, batch, confirmed)?;
        write(&tx)?;
        tx.commit()?;
        self.publish(update, batch);
        Ok(at)
    }
    pub(super) fn publish(&mut self, update: storage::Update, batch: &Batch) {
        self.patterns.invalidate(&update);
        update.publish(&mut self.store.graph);
        self.cursors.clear();
        for edit in &batch.changes {
            if let Key::Link(id) = edit.key() {
                self.guards.remove(&id);
                if let Edit::Put(f) = edit
                    && let Some(g) = guard(f)
                {
                    self.guards.insert(id, g);
                }
            }
        }
    }
    pub(super) fn stage_batch(
        &self,
        tx: &Transaction<'_>,
        ctx: &Context<'_>,
        batch: &Batch,
        confirmed: bool,
    ) -> Outcome<(Stamp, storage::Update)> {
        let (at, p) = self.access(tx, ctx)?;
        self.stage_authorized(tx, ctx, batch, confirmed, (at, p))
    }

    pub(super) fn stage_authorized(
        &self,
        tx: &Transaction<'_>,
        ctx: &Context<'_>,
        batch: &Batch,
        confirmed: bool,
        (mut at, p): (Stamp, Policy),
    ) -> Outcome<(Stamp, storage::Update)> {
        let (plan, update) = prepare(tx, &self.store.graph, ctx, batch, &at, &p)?;
        if plan.needs_confirmation && !(confirmed && p.confirm) {
            return Err(Fault::Confirmation);
        }
        at.revision += 1;
        for delta in &plan.changes {
            tx.execute(
                "INSERT INTO cognition_history VALUES(?,?,?,?,?,?)",
                params![
                    at.revision,
                    ctx.task,
                    ctx.subject,
                    ctx.now,
                    delta.key().encode(),
                    encode(delta)?
                ],
            )?;
        }
        super::journal::record(
            tx,
            ctx,
            at.revision,
            &super::journal::Event::Commit {
                evidence: batch.evidence.clone(),
                confirmed: plan.needs_confirmation,
                keys: plan.changes.iter().map(Delta::key).collect(),
            },
        )?;
        Ok((at, update))
    }
}

pub(super) fn prepare(
    tx: &Transaction<'_>,
    graph: &super::Graph,
    ctx: &Context<'_>,
    batch: &Batch,
    at: &Stamp,
    p: &Policy,
) -> Outcome<(Preview, storage::Update)> {
    if !p.write {
        return Err(Fault::Denied);
    }
    if &batch.at != at {
        return Err(Fault::Stale);
    }
    if !label(&batch.evidence) || batch.changes.is_empty() || batch.changes.len() > 65536 {
        return Err(Fault::Invalid("batch size or evidence"));
    }
    storage::advance(tx, at.revision)?;
    let mut keys = BTreeSet::new();
    let mut plan = Preview {
        changes: vec![],
        needs_confirmation: false,
    };
    let mut topology = vec![];
    let mut edits: Vec<_> = batch.changes.iter().collect();
    // New object identities must be available before resolving references.
    edits.sort_by_key(|e| !matches!(e, Edit::Put(Fact::Object { .. })));
    for edit in edits {
        let key = edit.key();
        if p.editable
            .as_ref()
            .is_some_and(|allowed| !allowed.contains(&key))
        {
            return Err(Fault::Denied);
        }
        if !keys.insert(key.clone()) {
            return Err(Fault::Invalid("duplicate change"));
        }
        let before = fetch(tx, &key)?;
        if p.editable.is_some() {
            let reserved: Option<String> = if matches!(key, Key::Link(_)) {
                tx.query_row("SELECT fact FROM cognition_reserved_link WHERE subject=? AND version=? AND k=?",
                    params![p.subject,p.version,key.encode()], |row| row.get(0)).optional()?
            } else {
                None
            };
            if let Some(raw) = reserved {
                if !matches!(edit, Edit::Put(f) if encode(f)? == raw) {
                    return Err(Fault::Denied);
                }
            } else if before.is_none()
                && matches!(key, Key::Link(_) | Key::Agreement(_) | Key::Object(_))
            {
                return Err(Fault::Denied);
            }
        }
        if before.as_ref().is_some_and(|d| !p.allows(&d.fact)) {
            return Err(Fault::Denied);
        }
        // A grant for an existing relation cannot be repurposed for another
        // subject. Moving a replica uses a separate host-controlled grant.
        if p.editable.is_some()
            && let (Some(old), Edit::Put(new)) = (&before, edit)
            && !same_scope(&old.fact, new)
        {
            return Err(Fault::Denied);
        }
        if let Some(doc) = &before {
            match &doc.fact {
                Fact::Link { id, kind, .. } => {
                    tx.execute("DELETE FROM cognition_guard WHERE id=?", [id])?;
                    topology.push(Change::Disconnect(*id));
                    if matches!(kind, Kind::Requires | Kind::HostedOn | Kind::DefaultOwner) {
                        plan.needs_confirmation = true;
                    }
                }
                Fact::Agreement { id, .. } => {
                    tx.execute("DELETE FROM cognition_party WHERE agreement=?1", [id])?;
                }
                Fact::Define { .. } => {
                    super::governance::index_definition(tx, &doc.fact, false)?;
                    plan.needs_confirmation = true;
                }
                _ => (),
            }
        }
        let after = match edit {
            Edit::Remove(_) => {
                if matches!(key, Key::Object(_)) {
                    return Err(Fault::Invalid("stable identity"));
                }
                if before.is_none() {
                    return Err(Fault::Denied);
                }
                tx.execute("DELETE FROM cognition_fact WHERE k=?1", [key.encode()])?;
                None
            }
            Edit::Put(f) => {
                if !p.allows(f) {
                    return Err(Fault::Denied);
                }
                validate(tx, f, ctx.now)?;
                super::governance::index_definition(tx, f, true)?;
                match f {
                    Fact::Object { id, class, .. } => match before.as_ref().map(|d| &d.fact) {
                        None => topology.push(Change::AddNode(*id)),
                        Some(Fact::Object { class: old, .. }) if old == class => (),
                        _ => return Err(Fault::Invalid("identity class change")),
                    },
                    Fact::Link {
                        id,
                        source,
                        kind,
                        target,
                        ..
                    } => {
                        if fetch(tx, &Key::Agreement(*id))?.is_some() {
                            return Err(Fault::Conflict);
                        }
                        if let Some((until, predicate)) = guard(f) {
                            tx.execute(
                                "INSERT INTO cognition_guard VALUES(?,?,?)",
                                params![id, until, predicate],
                            )?;
                        }
                        topology.push(Change::Connect {
                            relation: *id,
                            source: *source,
                            kind: kind.code(),
                            target: *target,
                        });
                    }
                    Fact::Agreement { id, parties, .. } => {
                        if fetch(tx, &Key::Link(*id))?.is_some() {
                            return Err(Fault::Conflict);
                        }
                        for party in parties {
                            tx.execute(
                                "INSERT OR IGNORE INTO cognition_party VALUES(?,?)",
                                [party.object, *id],
                            )?;
                        }
                    }
                    _ => (),
                }
                let doc = Document {
                    fact: f.clone(),
                    revision: at.revision + 1,
                    observed: ctx.now,
                    evidence: Some(batch.evidence.clone()),
                };
                let (tag, owner) = f.index();
                tx.execute(
                    "INSERT OR REPLACE INTO cognition_fact VALUES(?,?,?,?)",
                    params![key.encode(), tag, owner, encode(&doc)?],
                )?;
                Some(doc)
            }
        };
        plan.changes.push(Delta { before, after });
    }
    let update = storage::stage(tx, graph, &topology)?;
    super::levels::validate(tx, &batch.changes)?;
    check_groups(tx, &topology)?;
    Ok((plan, update))
}

fn same_scope(old: &Fact, new: &Fact) -> bool {
    match (old, new) {
        (
            Fact::Link {
                kind: a,
                target: ta,
                source: sa,
                ..
            },
            Fact::Link {
                kind: b,
                target: tb,
                source: sb,
                ..
            },
        ) => a == b && ta == tb && (sa == sb || *a == Kind::Owner),
        (Fact::Agreement { parties: a, .. }, Fact::Agreement { parties: b, .. }) => a == b,
        _ => true,
    }
}
