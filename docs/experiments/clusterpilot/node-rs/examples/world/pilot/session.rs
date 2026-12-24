//! One independently authorized task. Handles, continuations and receipts
//! cannot be reused across tasks. Only typed operations enter this boundary.
use super::*;
use clusterpilot_node::support::nonce;
use std::collections::{BTreeMap, BTreeSet};
use std::os::unix::fs::OpenOptionsExt;
use std::path::PathBuf;

/// A marker exists only until the task has ended and its review was saved.
/// The OS releases the lock if a client dies without closing its pipe.
struct Lease {
    path: PathBuf,
    _file: fs::File,
}
impl Lease {
    fn acquire(dir: &Path, task: &str) -> Outcome<Self> {
        let path = dir.join(format!("active-{task}"));
        let tmp = dir.join(format!("opening-{task}"));
        let file = fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(&tmp)
            .map_err(|_| Fault::Invalid("task storage"))?;
        file.try_lock().map_err(|_| Fault::Conflict)?;
        fs::rename(tmp, &path).map_err(|_| Fault::Invalid("task storage"))?;
        Ok(Self { path, _file: file })
    }
    fn done(&self) {
        let _ = fs::remove_file(&self.path);
    }
}

/// Finish the journal of an interrupted task. Never restart the agent,
/// return a generated answer, or send a second request to the target.
pub fn drain(k: &mut Kernel, dir: &Path) -> Outcome<Vec<String>> {
    let mut recovered = vec![];
    let contents = fs::read_dir(dir).map_err(|_| Fault::Invalid("task storage"))?;
    for entry in contents.flatten() {
        let file = entry.file_name();
        let Some(id) = file
            .to_str()
            .and_then(|v| v.strip_prefix("active-"))
            .filter(|id| valid_hex(id, 32))
        else {
            continue;
        };
        if !entry.file_type().is_ok_and(|t| t.is_file()) {
            continue;
        }
        let Ok(marker) = fs::OpenOptions::new().write(true).open(entry.path()) else {
            continue;
        };
        if marker.try_lock().is_err() {
            continue;
        }
        let c = Context {
            subject: "reviewer",
            task: id,
            now: now(),
        };
        let row = match k.task_entry(&c) {
            Ok(r) => r,
            Err(Fault::Denied) => {
                let _ = fs::remove_file(entry.path());
                continue;
            }
            Err(e) => return Err(e),
        };
        if row.ended.is_none() {
            k.end_task(&c, TaskState::Interrupted)?;
        }
        if row.review.is_none() {
            review(k, dir, id)?;
        }
        recovered.push(id.into());
        let _ = fs::remove_file(entry.path());
    }
    Ok(recovered)
}

#[derive(Debug, Deserialize)]
#[serde(tag = "op", rename_all = "snake_case", deny_unknown_fields)]
pub enum Tool {
    Overview {
        after: Option<String>,
    },
    ResolveName {
        name: String,
        entity: String,
        after: Option<String>,
    },
    Search {
        term: String,
        after: Option<String>,
    },
    Details {
        object: String,
    },
    WriteKnowledge {
        evidence: String,
        changes: Vec<KnowledgeChange>,
    },
    Explore {
        object: String,
        direction: Direction,
        kind: Option<Kind>,
        predicate: Option<String>,
    },
    Dependencies {
        object: String,
        #[serde(default)]
        shared: bool,
        #[serde(default)]
        registered: bool,
    },
    DependencyRoute {
        from: String,
        to: String,
        #[serde(default)]
        reverse: bool,
    },
    Resume {
        cursor: String,
    },
    Relation {
        link: String,
    },
    Owner {
        object: String,
    },
    MaintainedBy {
        owner: String,
    },
    InspectRegistry {
        project: String,
    },
    VerifyFact {
        device: String,
        project: String,
        topic: Topic,
    },
    ReadRelease {
        project: String,
        dependency: Option<String>,
    },
    ReadCopy {
        copy: String,
        dependency: Option<String>,
        #[serde(default)]
        exclude_release: bool,
    },
    AssignSelf {
        device: String,
    },
    RecordBuilder {
        device: String,
        project: String,
    },
    Finish {
        outcome: Finish,
        request: Option<String>,
        reason: Option<String>,
        #[serde(default)]
        lookup_only: bool,
    },
}
#[derive(Debug, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Topic {
    Owner,
    Builder,
}
#[derive(Debug, Deserialize, PartialEq)]
#[serde(rename_all = "snake_case")]
pub enum Finish {
    Complete,
    Incomplete,
}

// Optional front-end status, never an observation or a confirmed result.
pub const STOP_REASONS: &[&str] = &[
    "scope_mismatch",
    "unclear_target",
    "unmatched_dependency",
    "read_declined",
    "unavailable_source",
    "unsupported",
    "model_stopped",
    "tool_failed",
];

pub struct Session {
    lease: Option<Lease>,
    pub dir: PathBuf,
    pub key: String,
    pub grant: Grant,
    pub seen: Catalog,
    pub id: String,
    pub stamp: Stamp,
    pub sample: Option<target::Sample>,
    /// A role checked for a knowledge-dependent decision must still refer
    /// to the same target when the host dispatches the read.
    pub checked_release: Option<(Id, i64)>,
    last_inspected_release: Option<(Id, i64)>,
    pub checked_builder: Option<i64>,
    pub fact_checks: BTreeMap<Id, String>,
    pub unknown_checks: BTreeSet<Id>,
    pub registry_check: Option<String>,
    pub attempted: bool,
    pub closed: bool,
    pub changed: bool,
    pub calls: usize,
    successful: usize,
    reference_epoch: u32,
    pub until: i64,
    pub cursor: BTreeSet<String>,
    pub objects: BTreeMap<Id, String>,
    pub links: BTreeMap<Id, String>,
}

impl Session {
    pub fn start(k: &Kernel, dir: &Path, key: &str) -> Outcome<Self> {
        let id = nonce().map_err(|_| Fault::Invalid("task"))?;
        let db = db(dir)?;
        let grant = authenticate(&db, key, now())?;
        let seen = catalog(&db)?;
        let c = Context {
            subject: &grant.actor,
            task: &id,
            now: now(),
        };
        if k.stamp(&c)?.policy != grant.version {
            return Err(Fault::Denied);
        }
        let lease = Lease::acquire(dir, &id)?;
        let stamp = k.begin_task(&c)?;
        Ok(Self {
            lease: Some(lease),
            dir: dir.to_path_buf(),
            key: key.into(),
            id,
            stamp,
            until: grant.until,
            grant,
            seen,
            sample: None,
            checked_release: None,
            last_inspected_release: None,
            checked_builder: None,
            fact_checks: Default::default(),
            unknown_checks: Default::default(),
            registry_check: None,
            attempted: false,
            closed: false,
            changed: false,
            calls: 0,
            successful: 0,
            reference_epoch: 0,
            cursor: Default::default(),
            objects: Default::default(),
            links: Default::default(),
        })
    }
    pub fn context(&self) -> Context<'_> {
        Context {
            subject: &self.grant.actor,
            task: &self.id,
            now: now(),
        }
    }
    pub fn check(&self, k: &Kernel) -> Outcome<()> {
        if self.closed
            || now() >= self.until
            || authenticate(&db(&self.dir)?, &self.key, now())? != self.grant
        {
            return Err(Fault::Denied);
        }
        if k.stamp(&self.context())? != self.stamp {
            return Err(Fault::Stale);
        }
        Ok(())
    }
    pub fn object(&self, id: Id) -> Outcome<String> {
        self.objects.get(&id).cloned().ok_or(Fault::Denied)
    }
    fn reference(&self, name: &str) -> Outcome<Reference> {
        let id = Self::known(&self.objects, name)?;
        Ok(Reference {
            at: self.stamp.clone(),
            id,
        })
    }
    fn known(refs: &BTreeMap<Id, String>, name: &str) -> Outcome<Id> {
        refs.iter()
            .find(|(_, v)| *v == name)
            .map(|(k, _)| *k)
            .ok_or(Fault::Denied)
    }
    fn expect(&self, name: &str, id: Id) -> Outcome<()> {
        if self.reference(name)?.id != id {
            return Err(Fault::Denied);
        }
        Ok(())
    }
    fn bind(&mut self, id: Id) -> String {
        let n = self.objects.len() + 1;
        self.objects
            .entry(id)
            .or_insert_with(|| format!("o{}-{}-{n}", &self.id[..12], self.reference_epoch))
            .clone()
    }
    fn fields(&mut self, answer: &Answer, learned: &BTreeSet<Key>) -> Outcome<Value> {
        let mut fields = serde_json::Map::new();
        for (name, field) in &answer.fields {
            let mut definitions = vec![];
            for doc in &field.definitions {
                let Fact::Define {
                    object, definition, ..
                } = &doc.fact
                else {
                    return Err(Fault::Conflict);
                };
                let mut item = json!({"object":self.bind(*object),"definition":definition});
                if learned.contains(&doc.fact.key()) {
                    item["source"] = json!("agent");
                }
                definitions.push(item);
            }
            let mut entry = json!({"definitions":definitions,"conflict":field.conflict,
                "unknown":field.conflict || field.value.is_none()});
            if let Some(doc) = &field.value {
                let Fact::Attribute { value, unit, .. } = &doc.fact else {
                    return Err(Fault::Conflict);
                };
                entry["value"] = value.clone();
                entry["unit"] = json!(unit);
                entry["recorded"] = json!(doc.observed);
                if learned.contains(&doc.fact.key()) {
                    entry["source"] = json!("agent");
                }
            }
            if let Some(until) = field.valid_until {
                entry["valid_until"] = json!(until);
            }
            fields.insert(name.clone(), entry);
        }
        Ok(Value::Object(fields))
    }
    fn answer(&mut self, answer: Answer, learned: &BTreeSet<Key>, details: bool) -> Outcome<Value> {
        if answer.at != self.stamp || now() >= answer.until {
            return Err(Fault::Stale);
        }
        self.until = self.until.min(answer.until);
        let fields = details.then(|| self.fields(&answer, learned)).transpose()?;
        let mut note = None;
        let nodes: Vec<_> = answer
            .nodes
            .into_iter()
            .map(|n| {
                let kind = match n.class {
                    Class::Entity(t) => t,
                    Class::Group => "group".into(),
                    Class::Concept => "concept".into(),
                };
                let mut node = json!({"ref":self.bind(n.id),"type":kind,"name":n.name});
                if learned.contains(&Key::Object(n.id)) {
                    node["source"] = json!("agent");
                }
                if self.grant.scope.knowledge()
                    && let Some(matched) = n.matched
                    && matched != n.name
                {
                    node["matched_alias"] = json!(matched);
                }
                node
            })
            .collect();
        let mut links = vec![];
        for d in answer.facts {
            if details && let Fact::Wiki { text, .. } = &d.fact {
                let mut value = json!({"text":text,"recorded":d.observed});
                if learned.contains(&d.fact.key()) {
                    value["source"] = json!("agent");
                }
                note = Some(value);
            }
            if let Fact::Link {
                id,
                kind,
                source,
                target,
                ..
            } = d.fact
            {
                let n = self.links.len() + 1;
                let link = self
                    .links
                    .entry(id)
                    .or_insert_with(|| format!("r{}-{}-{n}", &self.id[..12], self.reference_epoch))
                    .clone();
                let mut value =
                    json!({"ref":link,"from":self.bind(source),"kind":kind,"to":self.bind(target)});
                if learned.contains(&Key::Link(id)) {
                    value["source"] = json!("agent");
                }
                if let Kind::Related(predicate) = &kind {
                    value["kind"] = json!("related");
                    value["predicate"] = json!(predicate);
                }
                if id == BUILDER && kind == Kind::Builds {
                    value["registration"] = match catalog(&db(&self.dir)?)?.relay_builds {
                        Some(true) => json!("confirmed"),
                        Some(false) => json!("contradicted"),
                        None => json!("unknown"),
                    };
                }
                links.push(value);
            }
        }
        let mut result = json!({"objects":nodes,"links":links,"truncated":answer.truncated});
        if let Some(fields) = fields {
            result["fields"] = fields;
            result["note"] = json!(note);
        }
        if self.grant.scope.knowledge()
            && let Some(after) = answer.after
        {
            result["after"] = json!(self.bind(after.id));
        }
        if let Some(decision) = answer.decision {
            result["decision"] = match decision {
                Decision::Owner(id) => json!({"owner":self.bind(id)}),
                other => json!(other),
            };
        }
        if !answer.unknown.is_empty() {
            result["unknown"] = json!(
                answer
                    .unknown
                    .into_iter()
                    .map(|id| self.bind(id))
                    .collect::<Vec<_>>()
            );
        }
        if let Some(cursor) = answer.cursor {
            self.cursor.insert(cursor.clone());
            result["next"] = json!(cursor);
        }
        Ok(result)
    }

    fn query(&mut self, k: &mut Kernel, q: Query) -> Outcome<Value> {
        let overview = matches!(q, Query::Overview { .. });
        let details = matches!(q, Query::Details { .. });
        let (answer, learned) = k.query_with_origins(&self.context(), q)?;
        let mut value = self.answer(answer, &learned, details)?;
        if overview && self.grant.scope == Scope::Maintain {
            value["maintainable_device"] = json!(self.objects.get(&HOST));
        }
        // A copy-scoped grant is an explicit starting point, even if the
        // overview normally folds that copy under its project.
        if overview && let Scope::Copy(id) = self.grant.scope.resource() {
            let slot = self.seen.slot(id)?;
            let r = Reference {
                at: self.stamp.clone(),
                id,
            };
            if self.grant.includes(&slot.registration)
                && let Ok(selected) = k.select(&self.context(), &r, &slot.registration)
            {
                self.until = self.until.min(selected.until);
                let name = slot.name.clone();
                let handle = self.bind(id);
                if let Some(nodes) = value["objects"].as_array_mut()
                    && !nodes.iter().any(|n| n["ref"] == handle)
                {
                    nodes.push(json!({"ref":handle, "type":"replica", "name":name}));
                }
                value["selected_copy"] = json!(handle);
            }
        }
        Ok(value)
    }
    /// Complete, read-only inventory for the current host (at most 32 slots).
    /// A registration may not yet have a graph node. Display references
    /// deliberately stay outside the object and relationship handle maps.
    fn registered_dependencies(&self, object: &str) -> Outcome<Value> {
        if self.grant.scope == Scope::Builder {
            return Err(Fault::Denied);
        }
        self.expect(object, HOST)?;
        let project = self.object(PROJECT)?;
        let current = catalog(&db(&self.dir)?)?;
        let observed = now();
        let mut objects = vec![
            json!({"ref":project,"type":"project","name":current.project}),
            json!({"ref":object,"type":"device","name":current.host}),
        ];
        let mut links = vec![];
        for (i, slot) in current.slots.iter().enumerate() {
            let r = &slot.registration;
            if r.host != HOST || r.project != PROJECT || observed >= r.until {
                return Err(Fault::Stale);
            }
            let copy = format!("v{}-{}-{i}", &self.id[..12], self.calls);
            objects.push(json!({"ref":copy, "type":"replica", "name":slot.name,
                "source":"target_registry", "display_only":true}));
            links.push(
                json!({"ref":format!("{copy}-project"),"from":project,"kind":"has_copy",
                "to":copy,"source":"target_registry","display_only":true}),
            );
            links.push(
                json!({"ref":format!("{copy}-host"),"from":copy,"kind":"hosted_on",
                "to":object,"source":"target_registry","display_only":true}),
            );
        }
        Ok(json!({"objects":objects,"links":links,"truncated":false,
            "source":"target_registry","observed":observed}))
    }
    fn inspect(&mut self, k: &mut Kernel) -> Outcome<Value> {
        if self.grant.scope == Scope::Builder {
            return Err(Fault::Denied);
        }
        let conn = db(&self.dir)?;
        let tx = conn.unchecked_transaction()?;
        let current = catalog(&tx)?;
        if self
            .checked_release
            .is_some_and(|r| Some(r) != current.release_at())
        {
            return Err(Fault::Stale);
        }
        let request = nonce().map_err(|_| Fault::Invalid("request"))?;
        let mut inspected = vec![];
        let mut copies = vec![];
        for slot in &current.slots {
            let id = slot.registration.replica;
            inspected.extend(slot.facts().into_iter().map(|f| f.key()));
            copies.push(json!({"name":slot.name,"release":Some(id)==current.release,
                "seen_ref":self.objects.get(&id),"permitted":self.grant.includes(&slot.registration)
                    && (self.grant.permits(Some(id))||(Some(id)==current.release&&self.grant.permits(None)))}));
        }
        let observed = now();
        let usage = self.guidance(k, &tx, &current, self.object(PROJECT)?, observed)?;
        tx.commit()?;
        k.receipt(
            &self.context(),
            Receipt {
                request: request.clone(),
                initiator: ORIGIN,
                relay: None,
                executor: ORIGIN,
                observed,
                inspected,
            },
        )?;
        self.registry_check = Some(request.clone());
        self.last_inspected_release = current.release_at();
        if self.grant.scope == Scope::RecallRelease && self.fact_checks.is_empty() {
            self.checked_release = current.release_at();
        }
        Ok(json!({"registry_check":request,"copies":copies,"observed":observed,"usage":usage}))
    }
    /// Resolve the key using references from this task. A missing graph edge
    /// never implies a negative registry observation.
    fn verify_fact(
        &mut self,
        k: &mut Kernel,
        project: &str,
        device: &str,
        topic: Topic,
    ) -> Outcome<Value> {
        if self.seen.local() || self.grant.scope == Scope::Builder {
            return Err(Fault::Denied);
        }
        self.expect(project, PROJECT)?;
        let current = catalog(&db(&self.dir)?)?;
        let bind_release = self.grant.scope.resource() == Scope::Release;
        let release = current.release_at();
        if bind_release
            && self
                .checked_release
                .or(self.last_inspected_release)
                .is_some_and(|role| Some(role) != release)
        {
            return Err(Fault::Stale);
        }
        let (key, source, version, changed_at, subject, value) = match topic {
            Topic::Builder => {
                self.expect(device, RELAY)?;

                (
                    BUILDER,
                    "builder_registry",
                    current.builder_version,
                    current.builder_changed_at,
                    current.relay.ok_or(Fault::Denied)?,
                    json!(current.relay_builds),
                )
            }
            Topic::Owner => {
                self.expect(device, HOST)?;
                let result = k.query(
                    &self.context(),
                    Query::Owner {
                        object: self.reference(device)?,
                    },
                )?;
                let value = match result.decision {
                    Some(Decision::Owner(OWNER)) => json!("本人"),
                    Some(Decision::Owner(TEAM)) => json!("运维团队"),
                    _ => Value::Null,
                };
                (
                    MAINTAINER,
                    "graph_owner",
                    self.stamp.revision,
                    None,
                    self.seen.host.clone(),
                    value,
                )
            }
        };
        let observed = now();
        let request = nonce().map_err(|_| Fault::Invalid("request"))?;
        k.receipt(
            &self.context(),
            Receipt {
                request: request.clone(),
                initiator: ORIGIN,
                relay: None,
                executor: ORIGIN,
                observed,
                inspected: vec![Key::Link(key)],
            },
        )?;
        if bind_release {
            self.checked_release = release;
        }
        if key == BUILDER {
            self.checked_builder = Some(version);
        }
        self.fact_checks.insert(key, request.clone());
        if value.is_null() {
            self.unknown_checks.insert(key);
        } else {
            self.unknown_checks.remove(&key);
        }
        Ok(
            json!({"fact_check":request,"project":self.seen.project,"subject":subject,
            "source":source,"version":version,"observed":observed,"changed_at":changed_at,
            "value":value,"known":!value.is_null()}),
        )
    }
    fn change(&mut self, k: &mut Kernel, fact: Fact, evidence: &str) -> Outcome<Value> {
        if self.changed {
            return Err(Fault::Invalid("edit_already_applied"));
        }
        let stamp = k.apply(
            &self.context(),
            &Batch {
                at: self.stamp.clone(),
                evidence: evidence.into(),
                changes: vec![Edit::Put(fact)],
            },
        )?;
        self.advance(stamp);
        Ok(json!({"written":true,"revision":self.stamp.revision,"references_expired":true}))
    }
    fn advance(&mut self, stamp: Stamp) {
        self.changed = true;
        self.reference_epoch += 1;
        self.stamp = stamp;
        self.objects.clear();
        self.links.clear();
        self.cursor.clear();
        self.registry_check = None;
        self.last_inspected_release = None;
        self.checked_release = None;
        self.checked_builder = None;
        self.fact_checks.clear();
        self.unknown_checks.clear();
    }
    fn write_knowledge(
        &mut self,
        k: &mut Kernel,
        evidence: String,
        changes: Vec<KnowledgeChange>,
    ) -> Outcome<Value> {
        if self.grant.scope != Scope::Learn {
            return Err(Fault::Denied);
        }
        let count = changes.len();
        let result = k.write_knowledge(
            &self.context(),
            &self.stamp,
            evidence,
            changes,
            |name| Self::known(&self.objects, name),
            |name| Self::known(&self.links, name),
        )?;
        self.advance(result.at);
        let refs = result
            .touched
            .into_iter()
            .map(|(name, id)| (name, self.bind(id)))
            .collect::<BTreeMap<_, _>>();
        Ok(
            json!({"written":true,"revision":self.stamp.revision,"changes":count,"references_expired":true,"refs":refs}),
        )
    }

    fn invoke(&mut self, k: &mut Kernel, tool: Tool) -> Outcome<Value> {
        use Tool::*;
        let budget = Budget {
            scans: 2048,
            output: 16,
        };
        let q = match tool {
            Overview { after } => Query::Overview {
                after: after.as_deref().map(|r| self.reference(r)).transpose()?,
                limit: 64,
            },
            ResolveName {
                name,
                entity,
                after,
            } => Query::ResolveName {
                term: name,
                class: match entity.as_str() {
                    "group" => Class::Group,
                    "concept" => Class::Concept,
                    _ => Class::Entity(entity),
                },
                after: after.as_deref().map(|r| self.reference(r)).transpose()?,
                limit: 64,
            },
            Search { term, after } => Query::Search {
                term,
                after: after.as_deref().map(|r| self.reference(r)).transpose()?,
                limit: 64,
            },
            Details { object } => {
                if !self.grant.scope.knowledge() {
                    return Err(Fault::Denied);
                }
                Query::Details {
                    object: self.reference(&object)?,
                    wiki: true,
                }
            }
            WriteKnowledge { evidence, changes } => {
                return self.write_knowledge(k, evidence, changes);
            }
            Explore {
                object,
                direction,
                kind,
                predicate,
            } => Query::Explore {
                walk: Walk {
                    root: self.reference(&object)?,
                    steps: vec![Hop {
                        direction,
                        kind: match (kind, predicate) {
                            (None, Some(name)) if self.grant.scope.knowledge() => {
                                Some(Kind::Related(name))
                            }
                            (kind, None) => kind,
                            _ => return Err(Fault::Invalid("ambiguous_relation")),
                        },
                    }],
                    repeat: false,
                },
                budget,
            },
            Dependencies {
                object,
                shared: true,
                registered: true,
            } => {
                return self.registered_dependencies(&object);
            }
            Dependencies {
                registered: true, ..
            } => return Err(Fault::Invalid("reverse_only")),
            Dependencies {
                object,
                shared,
                registered: false,
            } => Query::Dependencies {
                object: self.reference(&object)?,
                shared,
                budget,
            },
            DependencyRoute { from, to, reverse } => Query::DependencyRoute {
                from: self.reference(&from)?,
                to: self.reference(&to)?,
                reverse,
                budget,
            },
            Resume { cursor } => {
                if !self.cursor.remove(&cursor) {
                    return Err(Fault::Stale);
                }
                Query::Resume { cursor, budget }
            }
            Relation { link } => Query::Relation {
                at: self.stamp.clone(),
                id: Self::known(&self.links, &link)?,
            },
            Owner { object } => Query::Owner {
                object: self.reference(&object)?,
            },
            MaintainedBy { owner } => Query::MaintainedBy {
                owner: self.reference(&owner)?,
                limit: 64,
            },
            InspectRegistry { project } => {
                self.expect(&project, PROJECT)?;
                return self.inspect(k);
            }
            VerifyFact {
                device,
                project,
                topic,
            } => return self.verify_fact(k, &project, &device, topic),
            ReadRelease {
                project,
                dependency,
            } => {
                self.expect(&project, PROJECT)?;
                return self.read(k, None, dependency, budget, false);
            }
            ReadCopy {
                copy,
                dependency,
                exclude_release,
            } => {
                let id = self.reference(&copy)?.id;
                return self.read(k, Some(id), dependency, budget, exclude_release);
            }
            AssignSelf { device } => {
                if !matches!(self.grant.scope, Scope::Maintain | Scope::Page) {
                    return Err(Fault::Denied);
                }
                self.expect(&device, HOST)?;
                return self.set_owner(k, OWNER);
            }
            RecordBuilder { device, project } => {
                if self.grant.scope != Scope::Builder {
                    return Err(Fault::Denied);
                }
                self.expect(&device, RELAY)?;
                self.expect(&project, PROJECT)?;
                return self.change(
                    k,
                    Fact::link(BUILDER, RELAY, Kind::Builds, PROJECT),
                    "前台登记 · 构建职责，待核对服务登记",
                );
            }
            Finish { .. } => return Err(Fault::Invalid("finish")),
        };
        self.query(k, q)
    }
    pub fn set_owner(&mut self, k: &mut Kernel, owner: Id) -> Outcome<Value> {
        if !(owner == OWNER && self.grant.scope == Scope::Maintain
            || matches!(owner, OWNER | TEAM) && self.grant.scope == Scope::Page)
        {
            return Err(Fault::Denied);
        }
        self.check(k)?;
        if self.grant.generation
            != catalog(&db(&self.dir)?)?
                .slot(self.seen.release.ok_or(Fault::Denied)?)?
                .registration
                .generation
        {
            return Err(Fault::Stale);
        }
        let active = k.query(
            &self.context(),
            Query::Owner {
                object: Reference {
                    at: self.stamp.clone(),
                    id: HOST,
                },
            },
        )?;
        if active.decision == Some(Decision::Owner(owner)) {
            return Err(Fault::Invalid("already_assigned"));
        }
        // Only the owner's confirmed page choice, or the terminal's exact
        // maintain grant (self on HOST), can supply this instruction.
        k.trace_tool(
            &self.context(),
            "owner_instruction",
            json!({
                "device":HOST, "owner":owner,
                "basis":if self.grant.scope==Scope::Page { "owner_page" } else { "owner_grant" }
            }),
        )?;
        self.change(
            k,
            Fact::link(MAINTAINER, owner, Kind::Owner, HOST),
            "维护方变更 · 限定设备与责任人",
        )
    }
    fn read(
        &mut self,
        k: &mut Kernel,
        fixed: Option<Id>,
        dependency: Option<String>,
        budget: Budget,
        exclude_release: bool,
    ) -> Outcome<Value> {
        if let Some(target) = &dependency {
            self.expect(target, DATABASE)?;
        }
        let s = self.read_version(k, fixed, exclude_release)?;
        let id = s.registration.replica;
        let name = self.seen.slot(id)?.name.clone();
        let mut result = json!({"request":s.request,"role":s.role,"sampled":s.observed,"project":self.seen.project,
             "device":self.seen.host,"replica":name,"copy":self.bind(id),"generation":s.registration.generation,
             "branch":s.branch,"commit":s.commit,"verified":true});
        if dependency.is_some() {
            // A shortest project path might pass through a different copy.
            // Check the sampled copy first. If that link is missing, keep
            // evidence about the project separate from the copy's status.
            let mut route = |origin| {
                let at = self.stamp.clone();
                self.query(
                    k,
                    Query::DependencyRoute {
                        from: Reference {
                            at: at.clone(),
                            id: origin,
                        },
                        to: Reference { at, id: DATABASE },
                        reverse: false,
                        budget,
                    },
                )
                .unwrap_or_else(|_| json!({"decision":"unknown"}))
            };
            result["copy_dependency"] = route(id);
            if result["copy_dependency"]["decision"]
                .get("connected")
                .is_none()
            {
                result["project_dependency"] = route(PROJECT);
            }
        }
        Ok(result)
    }
    pub fn call(&mut self, k: &mut Kernel, name: &str, args: Value) -> Outcome<Value> {
        self.check(k)?;
        let mut data = args
            .as_object()
            .cloned()
            .ok_or(Fault::Invalid("arguments"))?;
        if data.insert("op".into(), json!(name)).is_some() {
            return Err(Fault::Invalid("op"));
        }
        let tool: Tool = serde_json::from_value(Value::Object(data))?;
        if let Tool::Finish {
            outcome,
            request,
            reason,
            lookup_only,
        } = tool
        {
            if lookup_only && (self.attempted || self.changed || request.is_some()) {
                return Err(Fault::Invalid("not_a_lookup"));
            }
            if let Some(reason) = reason {
                if outcome != Finish::Incomplete || !STOP_REASONS.contains(&reason.as_str()) {
                    return Err(Fault::Invalid("invalid_stop_reason"));
                }
                k.trace_tool(&self.context(), "stopped", json!({"reason":reason}))?;
            }
            let state = if outcome == Finish::Complete {
                if self.successful == 0
                    || request.as_deref() != self.sample.as_ref().map(|s| s.request.as_str())
                    || !lookup_only && self.grant.scope.can_read() && self.sample.is_none()
                    || !lookup_only
                        && matches!(
                            self.grant.scope,
                            Scope::Maintain | Scope::Builder | Scope::Learn
                        )
                        && !self.changed
                {
                    return Err(Fault::Invalid("missing_verified_result"));
                }
                TaskState::Completed
            } else {
                TaskState::Incomplete
            };
            return self.end(k, state);
        }
        if self.calls >= 128 {
            return Err(Fault::Invalid("task_limit"));
        }
        self.calls += 1;
        let result = self.invoke(k, tool);
        let summary = match &result {
            Err(e) => json!({"error":code(e)}),
            Ok(v) if name == "write_knowledge" => {
                json!({"written": v["written"],"revision":v["revision"],"changes":v["changes"]})
            }
            Ok(v) if name == "details" => {
                json!({"fields":v["fields"].as_object().map(serde_json::Map::len),"note":!v["note"].is_null(),"links":v["links"].as_array().map(Vec::len)})
            }
            Ok(v) if name == "dependencies" && v["source"] == "target_registry" => {
                json!({"source":"target_registry","observed":v["observed"],
                    "objects":v["objects"],"truncated":v["truncated"]})
            }
            Ok(v)
                if matches!(
                    name,
                    "dependency_route" | "owner" | "dependencies" | "resume" | "explore"
                ) && v["links"].as_array().is_some_and(|items| items.len() <= 16)
                    && v["objects"]
                        .as_array()
                        .is_some_and(|items| items.len() <= 18)
                    && serde_json::to_vec(v)?.len() <= 16384 =>
            {
                v.clone()
            }
            Ok(v) if v.get("objects").is_some() => {
                json!({"nodes":v["objects"].as_array().map(Vec::len),
                "edges":v["links"].as_array().map(Vec::len),"decision":v["decision"],"truncated":v["truncated"]})
            }
            Ok(v) => v.clone(),
        };
        if let Err(error) = k.trace_tool(&self.context(), name, summary) {
            if matches!(name, "read_release" | "read_copy") {
                self.sample = None;
            }
            return Err(error);
        }
        if result.is_ok() {
            self.successful += 1;
        }
        result
    }
    pub fn end(&mut self, k: &mut Kernel, state: TaskState) -> Outcome<Value> {
        if self.closed {
            return Err(Fault::Conflict);
        }
        let reviewer = Context {
            subject: "reviewer",
            task: &self.id,
            now: now(),
        };
        if matches!(k.stamp(&reviewer), Err(Fault::Stale)) {
            *k = Kernel::open(self.dir.join("graph.sqlite"))?;
        }
        k.end_task(&reviewer, state)?;
        self.closed = true;
        let reviewed = review(k, &self.dir, &self.id).is_ok();
        if let Some(lease) = self.lease.take()
            && reviewed
        {
            lease.done();
        }
        let activity = if self.changed {
            "change"
        } else if self.sample.is_some() {
            "verified_read"
        } else if self.attempted {
            "unverified_read"
        } else {
            "lookup"
        };
        Ok(json!({"task":self.id,"outcome":state,"activity":activity,"reviewed":reviewed}))
    }
}

/// Read *current* local registrations only for keys touched or actually
/// inspected. No free text from a model is treated as an observation.
pub fn review(k: &mut Kernel, dir: &Path, id: &str) -> Outcome<TaskReview> {
    let mut conn = db(dir)?;
    let registry = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
    let current = catalog(&registry)?;
    let time = now();
    let ctx = Context {
        subject: "reviewer",
        task: id,
        now: time,
    };
    if k.task_entry(&ctx)?.ended.is_none() {
        return Err(Fault::Conflict);
    }
    let report = k.review(&ctx)?;
    let mut fresh = BTreeSet::new();
    for finding in report.findings {
        let record = match finding.key {
            Key::Link(MAINTAINER) => {
                let log = k.journal(&ctx)?;
                let authorized = log.actions.iter().find_map(|action| match &action.event {
                    Event::Tool { name, result }
                        if name == "owner_instruction" && result["device"] == HOST =>
                    {
                        match (result["basis"].as_str(), result["owner"].as_u64()) {
                            (Some("owner_page" | "owner_grant"), Some(v))
                                if v == u64::from(OWNER) =>
                            {
                                Some((OWNER, action.at, action.revision))
                            }
                            (Some("owner_page"), Some(v)) if v == u64::from(TEAM) => {
                                Some((TEAM, action.at, action.revision))
                            }
                            _ => None,
                        }
                    }
                    _ => None,
                });
                // An old instruction is historical evidence, never a new command.
                if let Some((owner, issued, revision)) = authorized {
                    let fact = Fact::link(MAINTAINER, owner, Kind::Owner, HOST);
                    let obs = Observation {
                        record: Edit::Put(fact),
                        source: "所有者指定的维护分工".into(),
                        observed: issued,
                        until: i64::MAX,
                    };
                    match k.observe_versioned(&obs, time, revision + 1) {
                        Ok(_) | Err(Fault::Conflict) => (),
                        Err(e) => return Err(e),
                    }
                    fresh.insert(finding.key);
                }
                continue;
            }
            Key::Link(BUILDER) => current.relay_builds.map(|builds| {
                if builds {
                    Edit::Put(Fact::link(BUILDER, RELAY, Kind::Builds, PROJECT))
                } else {
                    Edit::Remove(Key::Link(BUILDER))
                }
            }),
            Key::Object(id) | Key::Link(id) => {
                let copy = if matches!(finding.key, Key::Link(_)) {
                    id / 2
                } else {
                    id
                };
                current
                    .slot(copy)
                    .ok()
                    .and_then(|slot| slot.facts().into_iter().find(|f| f.key() == finding.key))
                    .map(Edit::Put)
            }
            _ => None,
        };
        if let Some(record) = record {
            let is_builder = finding.key == Key::Link(BUILDER);
            fresh.insert(finding.key);
            let obs = Observation {
                record,
                source: "目标端当前登记".into(),
                observed: time,
                until: time + 60,
            };
            let recorded = if is_builder {
                k.observe_versioned(&obs, time, current.builder_version)
            } else {
                k.observe(&obs, time)
            };
            match recorded {
                Ok(_) | Err(Fault::Conflict) => (),
                Err(e) => return Err(e),
            }
        }
    }
    let result = k.review_current(&ctx, &fresh)?;
    registry.commit()?;
    Ok(result)
}

pub fn refresh_builder(k: &mut Kernel, dir: &Path) -> Outcome<Option<String>> {
    let pending = k.pending_change(&ctx("reviewer", "pending", now()), &Key::Link(BUILDER))?;
    let Some(registered) = catalog(&db(dir)?)?.relay_builds else {
        return Ok(None);
    };
    if let Some(id) = pending {
        review(k, dir, &id)?;
        return Ok(Some(id));
    }
    // An already verified assignment can later change in the registry.
    // Give this new observation its own task. The old answer, review and
    // evidence still describe the earlier point in time.
    let c = ctx("registry", "builder-presence", now());
    let seen = k.query(
        &c,
        Query::Explore {
            walk: Walk {
                root: Reference {
                    at: k.stamp(&c)?,
                    id: RELAY,
                },
                steps: vec![Hop {
                    direction: Direction::Outgoing,
                    kind: Some(Kind::Builds),
                }],
                repeat: false,
            },
            budget: Budget {
                scans: 256,
                output: 16,
            },
        },
    )?;
    if seen.truncated {
        return Err(Fault::Stale);
    }
    let exists = seen
        .facts
        .iter()
        .any(|d| d.fact == Fact::link(BUILDER, RELAY, Kind::Builds, PROJECT));
    if exists == registered {
        return Ok(None);
    }
    let id = nonce().map_err(|_| Fault::Invalid("task"))?;
    let c = Context {
        subject: "registry",
        task: &id,
        now: now(),
    };
    let lease = Lease::acquire(dir, &id)?;
    k.begin_task(&c)?;
    let request = nonce().map_err(|_| Fault::Invalid("request"))?;
    k.receipt(
        &c,
        Receipt {
            request: request.clone(),
            initiator: ORIGIN,
            relay: None,
            executor: ORIGIN,
            observed: c.now,
            inspected: vec![Key::Link(BUILDER)],
        },
    )?;
    k.trace_tool(
        &c,
        "builder_registry",
        json!({"registry_check":request,"observed":c.now,"registered":registered}),
    )?;
    let r = Context {
        subject: "reviewer",
        task: &id,
        now: now(),
    };
    k.end_task(&r, TaskState::Completed)?;
    review(k, dir, &id)?;
    lease.done();
    Ok(Some(id))
}
