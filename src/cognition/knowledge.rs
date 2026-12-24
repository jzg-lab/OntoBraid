//! Task-scoped, unverified knowledge. A writer supplies local names and
//! references it has seen, never persistent IDs, observations or permissions.
use super::{Answer, Event, governance::Build, journal, kernel::*, model::*};
use rusqlite::{Connection, params};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};

const ORIGIN: &str = "agent";

#[derive(Debug, Deserialize)]
#[serde(tag = "op", rename_all = "snake_case", deny_unknown_fields)]
pub enum KnowledgeChange {
    Entity {
        id: String,
        entity: String,
        name: String,
        #[serde(default)]
        aliases: Vec<String>,
    },
    Group {
        id: String,
        name: String,
        #[serde(default)]
        aliases: Vec<String>,
    },
    Concept {
        id: String,
        name: String,
        #[serde(default)]
        aliases: Vec<String>,
        basis: Vec<String>,
    },
    Rename {
        object: String,
        name: String,
        aliases: Option<Vec<String>>,
    },
    Note {
        object: String,
        text: String,
    },
    Attribute {
        object: String,
        field: String,
        value: Value,
        unit: Option<String>,
    },
    Define {
        object: String,
        field: String,
        meaning: String,
        format: DataType,
        unit: Option<String>,
        #[serde(default)]
        required: bool,
    },
    Relate {
        from: String,
        predicate: String,
        to: String,
    },
    Member {
        group: String,
        object: String,
    },
    ConceptOf {
        object: String,
        concept: String,
    },
    Unlink {
        link: String,
    },
    ClearAttribute {
        object: String,
        field: String,
    },
    ClearNote {
        object: String,
    },
}

#[derive(Debug)]
pub struct KnowledgeResult {
    pub at: Stamp,
    /// Only for the trusted host to rebind handles after the commit.
    pub touched: BTreeMap<String, Id>,
}

/// Structural agreement of the two journals is not proof of a claim.
#[derive(Debug, Serialize)]
pub struct KnowledgeCheck {
    pub batches: usize,
    pub paired: bool,
    pub current: usize,
    pub superseded: BTreeSet<Key>,
    pub concepts: BTreeMap<Id, BTreeSet<Id>>,
}

pub(super) fn check_task(db: &Connection, task: &str) -> Outcome<Option<KnowledgeCheck>> {
    let (author, has_edits): (String, bool) = db.query_row(
        "SELECT t.actor,
             EXISTS(SELECT 1 FROM cognition_trace WHERE task=t.task AND actor=t.actor
                AND json_extract(event,'$.tool.name')='knowledge_commit')
             OR (EXISTS(SELECT 1 FROM cognition_learner WHERE subject=t.actor AND version=t.policy)
                AND EXISTS(SELECT 1 FROM cognition_history WHERE task=t.task AND actor=t.actor))
         FROM cognition_task t WHERE task=?1",
        [task],
        |r| Ok((r.get(0)?, r.get(1)?)),
    )?;
    if !has_edits {
        return Ok(None);
    }
    let log = journal::entries(db, task)?;
    let mut operations = BTreeMap::<_, BTreeSet<Key>>::new();
    let mut latest = BTreeMap::new();
    // A registry repair has its own commit in the same task. It must not
    // be attributed to the learner or require a second knowledge trace.
    for op in log.operations.iter().filter(|op| op.actor == author) {
        let key = op.delta.key();
        operations
            .entry(op.revision)
            .or_default()
            .insert(key.clone());
        latest.insert(key, op);
    }
    let mut check = KnowledgeCheck {
        batches: operations.len(),
        paired: !operations.is_empty(),
        current: 0,
        superseded: BTreeSet::new(),
        concepts: BTreeMap::new(),
    };
    let mut commits = BTreeSet::new();
    let mut traces = BTreeSet::new();
    for action in log.actions.iter().filter(|action| action.actor == author) {
        let index = action.revision;
        let keys = operations.get(&index);
        match &action.event {
            Event::Commit { keys: reported, .. } => {
                check.paired &= commits.insert(index)
                    && keys.is_some_and(|actual| {
                        reported.len() == actual.len()
                            && reported.iter().cloned().collect::<BTreeSet<_>>() == *actual
                    });
            }
            Event::Tool { name, result } if name == "knowledge_commit" => {
                check.paired &=
                    traces.insert(index) && keys.is_some_and(|k| result["changes"] == k.len());
                let examples: BTreeMap<Id, BTreeSet<Id>> =
                    serde_json::from_value(result["concept_basis"].clone())?;
                for (id, basis) in &examples {
                    check.paired &=
                        keys.is_some_and(|k| k.contains(&Key::Object(*id))) && basis.len() >= 2;
                }
                check.concepts.extend(examples);
            }
            _ => (),
        }
    }
    check.paired &= commits.len() == check.batches && traces.len() == check.batches;
    let mut last = db.prepare_cached("SELECT max(revision) FROM cognition_history WHERE k=?")?;
    for (key, op) in latest {
        if last.query_row([key.encode()], |r| r.get::<_, i64>(0))? > op.revision {
            check.superseded.insert(key);
        } else if fetch(db, &key)? == op.delta.after {
            check.current += 1;
        } else {
            check.paired = false;
        }
    }
    Ok(Some(check))
}

/// Respect manual edits, registry writes and explicit removals, even when
/// they happen to have the same value as an earlier agent assertion.
fn writable(db: &Connection, key: &Key) -> Outcome<()> {
    let blocked: bool = db
        .prepare_cached(
            "SELECT EXISTS(SELECT 1 FROM cognition_history WHERE k=?1)
         AND NOT EXISTS(SELECT 1 FROM cognition_generated WHERE k=?1 AND origin=?2
         AND revision=(SELECT max(revision) FROM cognition_history WHERE k=?1))",
        )?
        .query_row(params![key.encode(), ORIGIN], |r| r.get(0))?;
    if blocked { Err(Fault::Denied) } else { Ok(()) }
}

/// Adding or removing an organizational edge must not change inherited
/// responsibility. Existing operational collections stay under host control.
fn check_group(db: &Connection, group: Id) -> Outcome<()> {
    writable(db, &Key::Object(group))?;
    let inherited: bool = db.query_row(
        "WITH RECURSIVE parents(id) AS (
            SELECT ?1 UNION SELECT source FROM graph_edge JOIN parents ON graph_edge.target=parents.id WHERE kind=?2
         ) SELECT EXISTS(SELECT 1 FROM graph_edge JOIN parents ON graph_edge.target=parents.id WHERE kind=?3)",
        params![group, Kind::Member.code(), Kind::DefaultOwner.code()], |r| r.get(0))?;
    if inherited {
        Err(Fault::Denied)
    } else {
        Ok(())
    }
}

fn link(build: &mut Build<'_>, db: &Connection, from: Id, kind: Kind, to: Id) -> Outcome<Edit> {
    if kind == Kind::Member {
        check_group(db, from)?;
    }
    // All custom predicates share one numeric kind in the CSR.
    let predicate = match &kind {
        Kind::Related(s) => Some(s),
        _ => None,
    };
    let present: bool = db
        .prepare_cached(
            "SELECT EXISTS(SELECT 1 FROM graph_edge e LEFT JOIN cognition_guard g ON e.id=g.id
         WHERE e.source=?1 AND e.kind=?2 AND e.target=?3 AND g.predicate IS ?4)",
        )?
        .query_row(params![from, kind.code(), to, predicate], |r| r.get(0))?;
    if present {
        return Err(Fault::Invalid("relation_already_exists"));
    }
    let id = build.allocate(encode(&("knowledge_link", from, &kind, to))?)?;
    Ok(Edit::Put(Fact::link(id, from, kind, to)))
}

impl Kernel {
    /// A reviewer can ask about one new concept from this exact task. Only
    /// its cited examples enter the brief. No fields, notes or hidden actions.
    pub fn concept_brief(&self, ctx: &Context<'_>, at: &Stamp, concept: Id) -> Outcome<Value> {
        let tx = self.store.db.unchecked_transaction()?;
        let (current, policy) = self.access(&tx, ctx)?;
        journal::review_access(&policy)?;
        if current != *at {
            return Err(Fault::Stale);
        }
        let check = check_task(&tx, ctx.task)?
            .filter(|c| c.paired)
            .ok_or(Fault::Denied)?;
        let sources = check.concepts.get(&concept).ok_or(Fault::Denied)?;
        if check.superseded.contains(&Key::Object(concept)) {
            return Err(Fault::Stale);
        }
        let Some(Document {
            fact:
                Fact::Object {
                    class: Class::Concept,
                    name,
                    ..
                },
            evidence,
            ..
        }) = fetch(&tx, &Key::Object(concept))?
        else {
            return Err(Fault::Conflict);
        };
        let mut examples = Vec::new();
        for source in sources.iter().take(8) {
            let Some(Document {
                fact:
                    Fact::Object {
                        class: Class::Entity(kind),
                        name,
                        ..
                    },
                ..
            }) = fetch(&tx, &Key::Object(*source))?
            else {
                return Err(Fault::Conflict);
            };
            let linked:bool=tx.prepare_cached(
                "SELECT EXISTS(SELECT 1 FROM graph_edge e LEFT JOIN cognition_guard g ON g.id=e.id
                  WHERE e.source=? AND e.kind=? AND e.target=? AND (g.until IS NULL OR g.until>?))"
            )?.query_row(params![source,Kind::ConceptOf.code(),concept,ctx.now],|r| r.get(0))?;
            examples.push(json!({"name":name,"type":kind,"linked":linked}));
        }
        Ok(
            json!({"knowledge_check":{"concept":name,"reason":evidence,"examples":examples,"total":sources.len()}}),
        )
    }

    /// The host resolves task handles. Local $names may be used in any order
    /// within one batch. No operation here can attest a resource registration.
    pub fn write_knowledge(
        &mut self,
        ctx: &Context<'_>,
        at: &Stamp,
        evidence: String,
        changes: Vec<KnowledgeChange>,
        known_object: impl Fn(&str) -> Outcome<Id>,
        known_link: impl Fn(&str) -> Outcome<Id>,
    ) -> Outcome<KnowledgeResult> {
        use KnowledgeChange::*;
        let tx = self.store.db.unchecked_transaction()?;
        let (current, mut policy) = self.access(&tx, ctx)?;
        if &current != at {
            return Err(Fault::Stale);
        }
        let allowed: bool = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM cognition_learner l JOIN cognition_task t
             ON t.actor=l.subject AND t.policy=l.version WHERE l.subject=? AND l.version=?
             AND t.task=? AND t.ended IS NULL AND t.started<=?)",
            params![ctx.subject, at.policy, ctx.task, ctx.now],
            |r| r.get(0),
        )?;
        if !allowed {
            return Err(Fault::Denied);
        }
        if !(1..=32).contains(&changes.len()) || !label(&evidence) {
            return Err(Fault::Invalid("batch size or evidence"));
        }
        let mut build = Build::new(&tx, ORIGIN.into())?;
        let mut touched = BTreeMap::new();
        let mut new_classes = BTreeMap::new();
        let mut edits = Vec::with_capacity(changes.len());
        let mut examples = BTreeMap::new();
        for change in &changes {
            let (local, class, name, aliases) = match change {
                Entity {
                    id,
                    entity,
                    name,
                    aliases,
                } => {
                    if matches!(entity.as_str(), "group" | "concept") {
                        return Err(Fault::Invalid("reserved_entity_type"));
                    }
                    (id, Class::Entity(entity.clone()), name, aliases)
                }
                Group { id, name, aliases } => (id, Class::Group, name, aliases),
                Concept {
                    id, name, aliases, ..
                } => (id, Class::Concept, name, aliases),
                _ => continue,
            };
            if local.len() > 256
                || !local.strip_prefix('$').is_some_and(label)
                || touched.contains_key(local)
            {
                return Err(Fault::Invalid("invalid_local_name"));
            }
            let id = build.allocate(encode(&("knowledge_object", at.revision, local))?)?;
            touched.insert(local.clone(), id);
            new_classes.insert(id, class.clone());
            edits.push(Edit::Put(Fact::Object {
                id,
                class,
                name: name.clone(),
                aliases: aliases.clone(),
            }));
        }

        let mut resolve = |name: &str| -> Outcome<Id> {
            if let Some(id) = touched.get(name) {
                return Ok(*id);
            }
            if name.starts_with('$') {
                return Err(Fault::Invalid("unknown_local_name"));
            }
            let id = known_object(name)?;
            touched.insert(name.into(), id);
            Ok(id)
        };
        for change in changes {
            let edit = match change {
                Entity { .. } | Group { .. } => continue,
                Concept { id, basis, .. } => {
                    if !(2..=32).contains(&basis.len()) {
                        return Err(Fault::Invalid("distinct_entity_examples_required"));
                    }
                    let sources = basis
                        .iter()
                        .map(|s| resolve(s))
                        .collect::<Outcome<BTreeSet<_>>>()?;
                    if sources.len() != basis.len() {
                        return Err(Fault::Invalid("distinct_entity_examples_required"));
                    }
                    for source in &sources {
                        let entity = match new_classes.get(source) {
                            Some(c) => matches!(c, Class::Entity(_)),
                            None => matches!(
                                fetch(&tx, &Key::Object(*source))?.map(|d| d.fact),
                                Some(Fact::Object {
                                    class: Class::Entity(_),
                                    ..
                                })
                            ),
                        };
                        if !entity {
                            return Err(Fault::Invalid("distinct_entity_examples_required"));
                        }
                    }
                    // A source of an idea is not an assertion of membership.
                    examples.insert(resolve(&id)?, sources);
                    continue;
                }
                Rename {
                    object,
                    name,
                    aliases,
                } => {
                    let id = resolve(&object)?;
                    let Some(Fact::Object {
                        class,
                        aliases: old,
                        ..
                    }) = fetch(&tx, &Key::Object(id))?.map(|doc| doc.fact)
                    else {
                        return Err(Fault::Denied);
                    };
                    Edit::Put(Fact::Object {
                        id,
                        class,
                        name,
                        aliases: aliases.unwrap_or(old),
                    })
                }
                Note { object, text } => {
                    if text.len() > 4096 {
                        return Err(Fault::Invalid("note_too_long"));
                    }
                    Edit::Put(Fact::Wiki {
                        object: resolve(&object)?,
                        text,
                    })
                }
                Attribute {
                    object,
                    field,
                    value,
                    unit,
                } => {
                    if value.is_object() || encode(&value)?.len() > 4096 {
                        return Err(Fault::Invalid("attribute_value"));
                    }
                    Edit::Put(Fact::Attribute {
                        object: resolve(&object)?,
                        field,
                        value,
                        unit,
                    })
                }
                Define {
                    object,
                    field,
                    meaning,
                    format,
                    unit,
                    required,
                } => Edit::Put(Fact::Define {
                    object: resolve(&object)?,
                    field,
                    definition: Definition {
                        meaning,
                        format,
                        unit,
                        required,
                    },
                }),
                Relate {
                    from,
                    predicate,
                    to,
                } => link(
                    &mut build,
                    &tx,
                    resolve(&from)?,
                    Kind::Related(predicate),
                    resolve(&to)?,
                )?,
                Member { group, object } => link(
                    &mut build,
                    &tx,
                    resolve(&group)?,
                    Kind::Member,
                    resolve(&object)?,
                )?,
                ConceptOf { object, concept } => link(
                    &mut build,
                    &tx,
                    resolve(&object)?,
                    Kind::ConceptOf,
                    resolve(&concept)?,
                )?,
                Unlink { link } => {
                    let key = Key::Link(known_link(&link)?);
                    match fetch(&tx, &key)?.map(|d| d.fact) {
                        Some(Fact::Link {
                            kind: Kind::Member,
                            source,
                            ..
                        }) => check_group(&tx, source)?,
                        Some(Fact::Link {
                            kind: Kind::Related(_) | Kind::ConceptOf,
                            ..
                        }) => (),
                        _ => return Err(Fault::Denied),
                    }
                    Edit::Remove(key)
                }
                ClearAttribute { object, field } => {
                    Edit::Remove(Key::Attribute(resolve(&object)?, field))
                }
                ClearNote { object } => Edit::Remove(Key::Wiki(resolve(&object)?)),
            };
            writable(&tx, &edit.key())?;
            edits.push(edit);
        }
        // Only this fully typed plan may use the normal graph transaction.
        policy.write = true;
        policy.editable = None;
        let batch = Batch {
            at: current.clone(),
            evidence,
            changes: edits,
        };
        let (next, update) = self.stage_authorized(&tx, ctx, &batch, false, (current, policy))?;
        for edit in &batch.changes {
            tx.execute(
                "INSERT OR REPLACE INTO cognition_generated VALUES(?,?,?)",
                params![edit.key().encode(), ORIGIN, next.revision],
            )?;
        }
        journal::record(
            &tx,
            ctx,
            next.revision,
            &Event::Tool {
                name: "knowledge_commit".into(),
                result: json!({"changes":batch.changes.len(), "concept_basis":examples}),
            },
        )?;
        tx.commit()?;
        self.publish(update, &batch);
        Ok(KnowledgeResult { at: next, touched })
    }

    /// Mark agent assertions only for the already authorized slice. A newer
    /// manual edit must not retain a stale origin marker.
    pub fn query_with_origins(
        &mut self,
        ctx: &Context<'_>,
        request: super::Query,
    ) -> Outcome<(Answer, BTreeSet<Key>)> {
        let answer = self.query(ctx, request)?;
        let tx = self.store.db.unchecked_transaction()?;
        if self.access(&tx, ctx)?.0 != answer.at {
            return Err(Fault::Stale);
        }
        let mut keys = BTreeSet::new();
        let mut statement = tx.prepare_cached(
            "SELECT EXISTS(SELECT 1 FROM cognition_generated g WHERE k=?1 AND origin=?2
             AND revision=(SELECT max(revision) FROM cognition_history h WHERE h.k=g.k))",
        )?;
        for key in answer.nodes.iter().map(|n| Key::Object(n.id)).chain(
            answer
                .facts
                .iter()
                .chain(
                    answer
                        .fields
                        .values()
                        .flat_map(|f| f.definitions.iter().chain(f.value.iter())),
                )
                .map(|d| d.fact.key()),
        ) {
            if statement.query_row(params![key.encode(), ORIGIN], |r| r.get::<_, bool>(0))? {
                keys.insert(key);
            }
        }
        Ok((answer, keys))
    }
}
