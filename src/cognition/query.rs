//! Scoped local RPC. Credentials, task identity and time come from the host.
#[path = "atlas.rs"]
mod atlas;
#[path = "current.rs"]
mod current;
#[path = "patterns.rs"]
mod patterns;
#[path = "projection.rs"]
mod projection;
use super::{
    Direction, Graph,
    journal::{self, ConceptUse, Event, LookupPurpose},
    kernel::*,
    model::*,
};
pub use atlas::*;
pub use current::*;
pub use patterns::*;
pub use projection::*;
use rusqlite::{Connection, OptionalExtension, params};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet, VecDeque};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Hop {
    pub direction: Direction,
    pub kind: Option<Kind>,
}
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Walk {
    pub root: Reference,
    pub steps: Vec<Hop>,
    pub repeat: bool,
}
#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Budget {
    pub scans: usize,
    pub output: usize,
}
impl Budget {
    fn check(self) -> Outcome<()> {
        if !(1..=100_000).contains(&self.scans) || !(1..=512).contains(&self.output) {
            return Err(Fault::Invalid("budget"));
        }
        Ok(())
    }
}
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Plane {
    Entities,
    Concepts,
    Layer(String),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Test {
    Equals(serde_json::Value),
    AtLeast(i64),
    AtMost(i64),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Condition {
    pub field: String,
    pub unit: Option<String>,
    pub test: Test,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "op", rename_all = "snake_case", deny_unknown_fields)]
pub enum Query {
    Filter {
        at: Stamp,
        candidates: Vec<Id>,
        conditions: Vec<Condition>,
    },
    Plane {
        plane: Plane,
        after: Option<Reference>,
        limit: usize,
    },
    Overview {
        after: Option<Reference>,
        limit: usize,
    },
    Search {
        term: String,
        after: Option<Reference>,
        limit: usize,
    },
    /// Match a whole display name or alias within one class. An unfinished
    /// page cannot establish uniqueness. This does not authorize use.
    ResolveName {
        term: String,
        class: Class,
        after: Option<Reference>,
        limit: usize,
    },
    Explore {
        walk: Walk,
        budget: Budget,
    },
    Route {
        from: Reference,
        to: Reference,
        via: Hop,
        budget: Budget,
    },
    /// A directed dependency check with two known, distinct endpoints.
    /// Reverse search changes the starting side, never the claimed direction.
    DependencyRoute {
        from: Reference,
        to: Reference,
        #[serde(default)]
        reverse: bool,
        budget: Budget,
    },
    /// Continue a truncated Explore or Dependencies query. Merge the new
    /// cards and links into the earlier pages of the same task and stamp.
    Resume {
        cursor: String,
        budget: Budget,
    },
    /// Bounded entity identities only, no induced graph or group memberships.
    Centers {
        at: Stamp,
        after: Option<Reference>,
        limit: usize,
    },
    Relation {
        at: Stamp,
        id: Id,
    },
    Details {
        object: Reference,
        #[serde(default)]
        wiki: bool,
    },
    Owner {
        object: Reference,
    },
    MaintainedBy {
        owner: Reference,
        limit: usize,
    },
    Impact {
        object: Reference,
        budget: Budget,
    },
    /// Follow registered dependencies, including copies. A shared-resource
    /// query also follows consumers back to their projects, under one budget.
    Dependencies {
        object: Reference,
        budget: Budget,
        #[serde(default)]
        shared: bool,
    },
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Card {
    pub id: Id,
    pub name: String,
    pub class: Class,
    pub layers: Vec<String>,
    pub matched: Option<String>,
}
#[derive(Debug, Default, Clone, Serialize)]
pub struct Field {
    pub definitions: Vec<Document>,
    pub value: Option<Document>,
    pub conflict: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub valid_until: Option<i64>,
}
impl Field {
    fn validate(&mut self) -> Outcome<()> {
        let mut expected = None;
        for d in &self.definitions {
            let Fact::Define { definition, .. } = &d.fact else {
                return Err(Fault::Conflict);
            };
            let signature = (&definition.meaning, &definition.unit, &definition.format);
            self.conflict |= expected.is_some_and(|s| s != signature);
            expected = Some(signature);
            if let Some(Document {
                fact: Fact::Attribute { unit, value, .. },
                ..
            }) = &self.value
            {
                self.conflict |= unit != &definition.unit || !definition.format.accepts(value);
            }
        }
        Ok(())
    }

    fn matches(&self, condition: &Condition) -> Option<bool> {
        let Fact::Attribute { unit, value, .. } = &self.value.as_ref()?.fact else {
            return None;
        };
        if self.conflict || unit != &condition.unit {
            return None;
        }
        let ordering = |n: i64| {
            if let Some(x) = value.as_i64() {
                return Some(x.cmp(&n));
            }
            if let Some(x) = value.as_u64() {
                return Some(i128::from(x).cmp(&i128::from(n)));
            }
            if n.unsigned_abs() > 1 << 53 {
                return None;
            }
            value.as_f64()?.partial_cmp(&(n as f64))
        };
        match &condition.test {
            Test::Equals(want) if std::mem::discriminant(value) == std::mem::discriminant(want) => {
                Some(value == want)
            }
            Test::Equals(_) => None,
            Test::AtLeast(n) => Some(ordering(*n)?.is_ge()),
            Test::AtMost(n) => Some(ordering(*n)?.is_le()),
        }
    }
}
#[derive(Debug, PartialEq, Eq, Clone, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Decision {
    Connected { hops: usize, omitted: usize },
    NoPathInScope,
    Owner(Id),
    Conflict,
    Unknown,
    Affected,
    NoneInScope,
}
#[derive(Debug, Serialize)]
pub struct Answer {
    pub at: Stamp,
    pub as_of: i64,
    pub until: i64,
    pub nodes: Vec<Card>,
    pub facts: Vec<Document>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub unknown: Vec<Id>,
    #[serde(skip_serializing_if = "BTreeMap::is_empty")]
    pub fields: BTreeMap<String, Field>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub decision: Option<Decision>,
    /// Only populated for impact checks. Known dependencies are useful
    /// even when the host has not verified the rest of the requested scope.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub coverage_complete: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub coverage: Option<String>,
    pub scanned: usize,
    pub truncated: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub cursor: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub after: Option<Reference>,
}
impl Answer {
    pub fn reference(&self, id: Id) -> Option<Reference> {
        self.nodes.iter().any(|n| n.id == id).then(|| Reference {
            at: self.at.clone(),
            id,
        })
    }
}

pub(super) struct Continuation {
    at: Stamp,
    task: String,
    from: i64,
    until: i64,
    traversal: Traversal,
    prefix: Option<current::Prefix>,
}
enum Traversal {
    Walk(WalkState),
    Dependencies(FollowState),
}
struct WalkState {
    steps: Vec<Hop>,
    repeat: bool,
    // Path state is (identity, next step). A later role can legitimately
    // expand the same identity with different edge constraints.
    queue: VecDeque<(Id, usize)>,
    seen: HashSet<(Id, usize)>,
    shown: HashSet<Id>,
    skip: usize,
}
struct FollowState {
    direction: Direction,
    queue: VecDeque<Id>,
    // A shared project query reverses from all discovered resources, in
    // discovery order, only after finishing the outgoing traversal.
    pivots: Option<VecDeque<Id>>,
    // Remember a vertex's discovery phase, not every link on every page.
    discovered: HashMap<Id, Direction>,
    kind: usize,
    skip: usize,
}
impl FollowState {
    fn new(id: Id, direction: Direction, reverse: bool) -> Self {
        Self {
            direction,
            queue: VecDeque::from([id]),
            pivots: reverse.then(VecDeque::new),
            discovered: HashMap::from([(id, direction)]),
            kind: 0,
            skip: 0,
        }
    }
}
const DEPENDENCY_KINDS: [Kind; 3] = [Kind::Requires, Kind::HostedOn, Kind::HasCopy];

enum RoutePlan {
    Via(Hop),
    Dependencies { reverse: bool },
}

struct View<'a> {
    db: &'a Connection,
    graph: &'a Graph,
    guards: &'a HashMap<Id, Guard>,
    p: Policy,
    current: Option<current::Checking<'a>>,
    answer: Answer,
}
impl View<'_> {
    fn visible(&self, f: &Fact) -> bool {
        self.p.allows(f) && f.live(self.answer.as_of)
    }
    fn hide_source(&self, mut doc: Document) -> Document {
        if !self.p.evidence {
            doc.evidence = None
        }
        doc
    }
    fn document(&self, key: &Key) -> Outcome<Option<Document>> {
        Ok(fetch(self.db, key)?
            .filter(|d| self.visible(&d.fact))
            .map(|d| self.hide_source(d)))
    }
    fn check(&self, r: &Reference) -> Outcome<()> {
        if self.answer.at != r.at {
            return Err(Fault::Stale);
        }
        if !self.p.sees(r.id) || self.document(&Key::Object(r.id))?.is_none() {
            return Err(Fault::Denied);
        }
        Ok(())
    }
    fn owned(&self, id: Id, tag: &str) -> Outcome<Vec<Document>> {
        let mut stmt = self
            .db
            .prepare_cached("SELECT body FROM cognition_fact WHERE tag=? AND owner=? ORDER BY k")?;
        let mut rows = stmt.query(rusqlite::params![tag, id])?;
        let mut values = vec![];
        while let Some(row) = rows.next()? {
            let d: Document = decode(&row.get::<_, String>(0)?)?;
            if self.visible(&d.fact) {
                values.push(self.hide_source(d))
            }
        }
        Ok(values)
    }
    fn card(&self, id: Id) -> Outcome<Card> {
        let Some(Document {
            fact: Fact::Object { name, class, .. },
            ..
        }) = self.document(&Key::Object(id))?
        else {
            return Err(Fault::Denied);
        };
        let layers = self
            .owned(id, "layer")?
            .into_iter()
            .filter_map(|d| match d.fact {
                Fact::Layer { layer, .. } => Some(layer),
                _ => None,
            })
            .collect();
        Ok(Card {
            id,
            name,
            class,
            layers,
            matched: None,
        })
    }
    fn push(&mut self, d: Document) {
        if let Fact::Link { until: Some(t), .. } = d.fact {
            self.answer.until = self.answer.until.min(t)
        }
        self.answer.facts.push(d);
    }
    fn links(&mut self, id: Id, dir: Direction, kind: Kind) -> Outcome<Vec<(Id, Document)>> {
        let mut links = Vec::new();
        if !self.p.sees(id) {
            return Ok(links);
        }
        if let Some(row) = self.graph.neighbors(id, dir, Some(kind.code()))? {
            for edge in row.iter() {
                if self.p.sees(edge.node)
                    && self.p.relation(edge.relation)
                    && let Some(doc) = self.document(&Key::Link(edge.relation))?
                    && matches!(&doc.fact,Fact::Link{kind:k,..} if *k==kind)
                    && self.usable(&doc)?
                {
                    links.push((edge.node, doc))
                }
            }
        }
        Ok(links)
    }
}

impl Answer {
    fn empty(at: Stamp, now: i64, until: i64) -> Self {
        Self {
            at,
            as_of: now,
            until,
            nodes: vec![],
            facts: vec![],
            unknown: vec![],
            fields: Default::default(),
            decision: None,
            coverage_complete: None,
            coverage: None,
            scanned: 0,
            truncated: false,
            cursor: None,
            after: None,
        }
    }
}

impl Kernel {
    pub fn query(&mut self, ctx: &Context<'_>, request: Query) -> Outcome<Answer> {
        self.read_with_levels(ctx, request, false).map(|(a, _)| a)
    }

    /// The UI can request just the levels needed to draw an authorized path.
    /// Resolve them in the same transaction as the rows and the read journal.
    pub(super) fn read_with_levels(
        &mut self,
        ctx: &Context<'_>,
        request: Query,
        project: bool,
    ) -> Outcome<(Answer, Vec<super::RankedLevel>)> {
        self.read_scoped(ctx, request, project, None)
    }

    fn read_scoped(
        &mut self,
        ctx: &Context<'_>,
        request: Query,
        project: bool,
        report: Option<&mut LinkReport>,
    ) -> Outcome<(Answer, Vec<super::RankedLevel>)> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        let answer = Answer::empty(at, ctx.now, p.until);
        let mut view = View {
            current: report.map(current::Checking::new),
            db: &tx,
            graph: &self.store.graph,
            guards: &self.guards,
            p,
            answer,
        };
        self.cursors.retain(|_, state| {
            state.until > ctx.now && state.at.revision == view.answer.at.revision
        });
        let question = matches!(
            &request,
            Query::Search { .. }
                | Query::ResolveName { .. }
                | Query::Filter { .. }
                | Query::Route { .. }
                | Query::DependencyRoute { .. }
                | Query::Explore { .. }
                | Query::Dependencies { .. }
                | Query::Impact { .. }
                | Query::MaintainedBy { .. }
        );
        let mut uses = vec![];
        let mut partial = false;
        let pending = match request {
            Query::Filter {
                at,
                candidates,
                conditions,
            } => {
                let mut witnesses = BTreeMap::new();
                view.filter(&at, &candidates, &conditions, &mut witnesses)?;
                partial = witnesses.len() > 128;
                uses.extend(witnesses.into_values().take(128));
                None
            }
            Query::Plane {
                plane,
                after,
                limit,
            } => {
                view.list(Directory::Plane(&plane), after, limit)?;
                None
            }
            Query::Route {
                from,
                to,
                via,
                budget,
            } => {
                budget.check()?;
                view.check(&from)?;
                view.check(&to)?;
                view.route(from.id, to.id, RoutePlan::Via(via), budget)?;
                None
            }
            Query::DependencyRoute {
                from,
                to,
                reverse,
                budget,
            } => {
                budget.check()?;
                view.check(&from)?;
                view.check(&to)?;
                if from.id == to.id {
                    return Err(Fault::Invalid("distinct dependency endpoints"));
                }
                view.route(from.id, to.id, RoutePlan::Dependencies { reverse }, budget)?;
                None
            }
            Query::Overview { after, limit } => {
                view.list(Directory::Overview, after, limit)?;
                None
            }
            Query::Search { term, after, limit } => {
                if !label(&term) {
                    return Err(Fault::Invalid("term"));
                }
                view.list(Directory::Search(term.to_lowercase(), None), after, limit)?;
                None
            }
            Query::ResolveName {
                term,
                class,
                after,
                limit,
            } => {
                if !label(&term) || matches!(&class,Class::Entity(name) if !label(name)) {
                    return Err(Fault::Invalid("name or class"));
                }
                view.list(
                    Directory::Search(term.to_lowercase(), Some(&class)),
                    after,
                    limit,
                )?;
                None
            }
            Query::Centers { at, after, limit } => {
                if at != view.answer.at {
                    return Err(Fault::Stale);
                }
                view.list(Directory::Centers, after, limit)?;
                None
            }
            Query::Relation { at, id } => {
                if at != view.answer.at {
                    return Err(Fault::Stale);
                }
                let link = view.document(&Key::Link(id))?.ok_or(Fault::Denied)?;
                view.answer.scanned = 1;
                if view.usable(&link)? {
                    for object in link.fact.objects() {
                        view.answer.nodes.push(view.card(object)?);
                    }
                    view.push(link);
                } else {
                    view.answer.decision = Some(Decision::Unknown);
                }
                None
            }
            Query::Details { object, wiki } => {
                view.check(&object)?;
                view.details(object.id, wiki)?;
                None
            }
            Query::Owner { object } => {
                view.check(&object)?;
                view.owner(object.id)?;
                None
            }
            Query::MaintainedBy { owner, limit } => {
                view.check(&owner)?;
                view.team(owner.id, limit)?;
                None
            }
            Query::Impact { object, budget } => {
                view.check(&object)?;
                budget.check()?;
                view.impact(object.id, budget)?;
                None
            }
            Query::Dependencies {
                object,
                budget,
                shared,
            } => {
                view.check(&object)?;
                budget.check()?;
                let root = view.card(object.id)?;
                let project = matches!(&root.class, Class::Entity(kind) if kind == "project");
                view.answer.nodes.push(root);
                let direction = if shared && !project {
                    Direction::Incoming
                } else {
                    Direction::Outgoing
                };
                let state = FollowState::new(object.id, direction, shared && project);
                view.advance(Traversal::Dependencies(state), budget)?
            }
            Query::Explore { walk, budget } => {
                budget.check()?;
                view.check(&walk.root)?;
                if walk.steps.is_empty() || walk.steps.len() > 64 {
                    return Err(Fault::Invalid("steps"));
                }
                let root = walk.root.id;
                let card = view.card(root)?;
                if card.class == Class::Concept
                    && walk.steps[0].direction == Direction::Incoming
                    && walk.steps[0].kind == Some(Kind::ConceptOf)
                {
                    uses.push(ConceptUse::Members { concept: root });
                }
                view.answer.nodes.push(card);
                let state = WalkState {
                    steps: walk.steps,
                    repeat: walk.repeat,
                    queue: VecDeque::from([(root, 0)]),
                    seen: HashSet::from([(root, 0)]),
                    shown: HashSet::from([root]),
                    skip: 0,
                };
                view.advance(Traversal::Walk(state), budget)?
            }
            Query::Resume { cursor, budget } => {
                budget.check()?;
                let current = self.cursors.get(&cursor).ok_or(Fault::Stale)?;
                if current.at != view.answer.at
                    || ctx.task != current.task
                    || ctx.now < current.from
                    || current.prefix.as_ref().map(|p| p.policy)
                        != view.current.as_ref().map(|c| c.report.policy)
                {
                    return Err(Fault::Stale);
                }
                view.answer.until = current.until;
                let state = self.cursors.remove(&cursor).ok_or(Fault::Stale)?;
                if let (Some(checking), Some(prefix)) = (&mut view.current, state.prefix) {
                    checking.resume(&tx, prefix)?;
                }
                view.advance(state.traversal, budget)?
            }
        };
        let levels = if project {
            let ids = view
                .answer
                .nodes
                .iter()
                .flat_map(|node| node.layers.iter().cloned())
                .collect();
            super::levels::selected(&tx, &view.p, ids)?
        } else {
            vec![]
        };
        let mut answer = view.answer;
        journal::record(
            &tx,
            ctx,
            answer.at.revision,
            &Event::Lookup {
                purpose: Some(if question {
                    LookupPurpose::Question { uses, partial }
                } else {
                    LookupPurpose::Browse
                }),
                objects: answer
                    .nodes
                    .iter()
                    .map(|n| n.id)
                    .chain(answer.unknown.iter().copied())
                    .collect(),
            },
        )?;
        if let Some(checking) = &view.current {
            journal::record(
                &tx,
                ctx,
                answer.at.revision,
                &Event::Tool {
                    name: "current_links".into(),
                    result: serde_json::to_value(&*checking.report)?,
                },
            )?;
        }
        let prefix = match (view.current, pending.is_some()) {
            (Some(current), true) => Some(current.checkpoint(&tx)?),
            _ => None,
        };
        tx.commit()?;
        if let Some(traversal) = pending {
            let state = Continuation {
                at: answer.at.clone(),
                task: ctx.task.to_owned(),
                from: ctx.now,
                until: answer.until,
                prefix,
                traversal,
            };
            let id = crate::support::nonce().map_err(|_| Fault::Invalid("continuation"))?;
            if self.cursors.len() >= 64 {
                let oldest = self
                    .cursors
                    .iter()
                    .min_by_key(|(_, v)| v.from)
                    .unwrap()
                    .0
                    .clone();
                self.cursors.remove(&oldest);
            }
            self.cursors.insert(id.clone(), state);
            answer.cursor = Some(id);
        }
        Ok((answer, levels))
    }
}

impl View<'_> {
    fn advance(&mut self, mut traversal: Traversal, budget: Budget) -> Outcome<Option<Traversal>> {
        match &mut traversal {
            Traversal::Walk(state) => self.walk(state, budget)?,
            Traversal::Dependencies(state) => self.follow(state, &DEPENDENCY_KINDS, budget)?,
        }
        Ok(self.answer.truncated.then_some(traversal))
    }
    fn walk(&mut self, state: &mut WalkState, budget: Budget) -> Outcome<()> {
        while let Some(&(node, phase)) = state.queue.front() {
            let step = &state.steps[phase];
            let next = if phase + 1 == state.steps.len() {
                state.repeat.then_some(0)
            } else {
                Some(phase + 1)
            };
            let row = self
                .graph
                .window(
                    node,
                    step.direction,
                    step.kind.as_ref().map(Kind::code),
                    state.skip,
                    256,
                )?
                .ok_or(Fault::Conflict)?;
            for edge in row.iter() {
                if !self.active(edge, step.kind.as_ref()) {
                    state.skip += 1;
                    continue;
                }
                if self.answer.scanned >= budget.scans || self.answer.facts.len() >= budget.output {
                    self.answer.truncated = true;
                    return Ok(());
                }
                state.skip += 1;
                self.answer.scanned += 1;
                let doc = self
                    .document(&Key::Link(edge.relation))?
                    .ok_or(Fault::Conflict)?;
                if !self.usable(&doc)? {
                    continue;
                }
                self.push(doc);
                if state.shown.insert(edge.node) {
                    self.answer.nodes.push(self.card(edge.node)?);
                }
                if let Some(next) = next
                    && state.seen.insert((edge.node, next))
                {
                    state.queue.push_back((edge.node, next));
                }
            }
            if row.len() < 256 {
                state.queue.pop_front();
                state.skip = 0;
            }
        }
        Ok(())
    }
}

enum Directory<'a> {
    Overview,
    Plane(&'a Plane),
    // With a requested class, only exact matches qualify.
    Search(String, Option<&'a Class>),
    Centers,
}

impl View<'_> {
    fn list(
        &mut self,
        directory: Directory<'_>,
        after: Option<Reference>,
        limit: usize,
    ) -> Outcome<()> {
        if !(1..=512).contains(&limit) {
            return Err(Fault::Invalid("output limit"));
        }
        if let Some(r) = &after {
            self.check(r)?
        }
        let mut stmt = self.db.prepare(
            "SELECT owner,body FROM cognition_fact WHERE tag='object' AND owner>? ORDER BY owner",
        )?;
        let mut rows = stmt.query([after.map_or(-1, |r| i64::from(r.id))])?;
        while let Some(row) = rows.next()? {
            let id = row.get(0)?;
            if !self.p.sees(id) {
                continue;
            }
            let doc: Document = decode(&row.get::<_, String>(1)?)?;
            let Fact::Object {
                name,
                aliases,
                class,
                ..
            } = doc.fact
            else {
                return Err(Fault::Conflict);
            };
            self.answer.scanned += 1;
            let matched = if matches!(directory, Directory::Centers) {
                if !matches!(class, Class::Entity(_)) {
                    continue;
                }
                None
            } else if let Directory::Search(q, exact) = &directory {
                if exact.is_some_and(|requested| requested != &class) {
                    continue;
                }
                // Preserve one witness per object. A substring of the
                // display name must not mask a later exact alias.
                let mut hit = None;
                for label in std::iter::once(&name).chain(&aliases) {
                    let normalized = label.to_lowercase();
                    if normalized == *q {
                        hit = Some(label);
                        break;
                    }
                    if exact.is_none() && hit.is_none() && normalized.contains(q) {
                        hit = Some(label);
                    }
                }
                let Some(hit) = hit else {
                    continue;
                };
                Some(hit.clone())
            } else if let Directory::Plane(projection) = directory {
                let keep = match projection {
                    Plane::Entities => class != Class::Concept,
                    Plane::Concepts => class == Class::Concept,
                    Plane::Layer(layer) => self.document(&Key::Layer(id, layer.clone()))?.is_some(),
                };
                if !keep {
                    continue;
                }
                None
            } else {
                if class == Class::Concept {
                    continue;
                }
                let mut parents = self.links(id, Direction::Incoming, Kind::Member)?;
                if matches!(&class,Class::Entity(t) if t=="replica") {
                    parents.extend(self.links(id, Direction::Incoming, Kind::HasCopy)?);
                }
                if !parents.is_empty() {
                    let mut exceptions = self.links(id, Direction::Incoming, Kind::Owner)?;
                    exceptions.extend(self.links(id, Direction::Incoming, Kind::Excluded)?);
                    for (_, doc) in parents.iter().chain(&exceptions) {
                        self.bound(doc)
                    }
                    if exceptions.is_empty() {
                        continue;
                    }
                }
                None
            };
            if self.answer.nodes.len() == limit {
                self.answer.truncated = true;
                self.answer.after = self
                    .answer
                    .nodes
                    .last()
                    .and_then(|n| self.answer.reference(n.id));
                break;
            }
            if matches!(directory, Directory::Centers) {
                self.answer.nodes.push(Card {
                    id,
                    class,
                    name,
                    layers: vec![],
                    matched: None,
                });
            } else {
                let mut card = self.card(id)?;
                card.matched = matched;
                self.answer.nodes.push(card);
            }
        }
        if matches!(directory, Directory::Plane(_)) {
            let visible: BTreeSet<_> = self.answer.nodes.iter().map(|n| n.id).collect();
            let mut agreements = BTreeSet::new();
            for &id in &visible {
                if let Some(neighbors) = self.graph.neighbors(id, Direction::Outgoing, None)? {
                    for n in neighbors.iter() {
                        if visible.contains(&n.node)
                            && self.active(n, None)
                            && let Some(d) = self.document(&Key::Link(n.relation))?
                        {
                            if self.answer.facts.len() == 512 {
                                self.answer.truncated = true;
                                return Ok(());
                            }
                            self.push(d);
                        }
                    }
                }
                let mut stmt = self.db.prepare_cached(
                    "SELECT agreement FROM cognition_party WHERE object=? ORDER BY agreement",
                )?;
                for row in stmt.query_map([id], |r| r.get::<_, Id>(0))? {
                    let relation = row?;
                    if agreements.insert(relation)
                        && let Some(d) = self.document(&Key::Agreement(relation))?
                        && d.fact.objects().iter().all(|node| visible.contains(node))
                    {
                        if self.answer.facts.len() == 512 {
                            self.answer.truncated = true;
                            return Ok(());
                        }
                        self.push(d)
                    }
                }
            }
        } else if matches!(directory, Directory::Overview) {
            let visible: BTreeSet<_> = self.answer.nodes.iter().map(|n| n.id).collect();
            for &id in &visible {
                for kind in [
                    Kind::DefaultOwner,
                    Kind::Owner,
                    Kind::Excluded,
                    Kind::Summary,
                ] {
                    for (other, d) in self.links(id, Direction::Outgoing, kind)? {
                        if visible.contains(&other) {
                            self.push(d)
                        }
                    }
                }
            }
        }
        Ok(())
    }
    // Only read requested fields on the supplied candidates. Missing facts,
    // mismatched units and ambiguous definitions cannot qualify a resource.
    fn reading(&mut self, mut doc: Document) -> Outcome<Field> {
        let mut field = Field::default();
        if let Some((observed, until, source)) = self
            .db
            .prepare_cached(
                "SELECT observed,until,source FROM cognition_readings WHERE k=? AND revision=?",
            )?
            .query_row(params![doc.fact.key().encode(), doc.revision], |r| {
                Ok((
                    r.get::<_, i64>(0)?,
                    r.get::<_, i64>(1)?,
                    r.get::<_, String>(2)?,
                ))
            })
            .optional()?
        {
            field.valid_until = Some(until);
            if observed > self.answer.as_of || self.answer.as_of >= until {
                return Ok(field);
            }
            self.answer.until = self.answer.until.min(until);
            doc.observed = observed;
            doc.evidence = self.p.evidence.then_some(source);
        }
        field.value = Some(doc);
        Ok(field)
    }

    fn filter(
        &mut self,
        at: &Stamp,
        candidates: &[Id],
        conditions: &[Condition],
        witnesses: &mut BTreeMap<(Id, String), ConceptUse>,
    ) -> Outcome<()> {
        if at != &self.answer.at {
            return Err(Fault::Stale);
        }
        if !(1..=128).contains(&candidates.len()) || !(1..=8).contains(&conditions.len()) {
            return Err(Fault::Invalid("filter size"));
        }
        for condition in conditions {
            if !label(&condition.field)
                || !condition.unit.as_deref().is_none_or(label)
                || matches!(&condition.test,Test::Equals(v) if v.is_null()||v.is_object()||v.is_array())
            {
                return Err(Fault::Invalid("filter condition"));
            }
            if self
                .p
                .fields
                .as_ref()
                .is_some_and(|allowed| !allowed.contains(&condition.field))
            {
                return Err(Fault::Denied);
            }
        }
        let mut seen = HashSet::new();
        'candidate: for &id in candidates {
            if !seen.insert(id) {
                continue;
            }
            let card = self.card(id)?;
            self.answer.scanned += 1;
            let mut owners = BTreeMap::from([(id, None)]);
            for (concept, link) in self.links(id, Direction::Outgoing, Kind::ConceptOf)? {
                self.bound(&link);
                if let Fact::Link { id, .. } = link.fact {
                    owners.insert(concept, Some(id));
                }
            }
            let mut unknown = false;
            for condition in conditions {
                let key = &condition.field;
                let mut field = match self.document(&Key::Attribute(id, key.clone()))? {
                    Some(doc) => self.reading(doc)?,
                    None => Field::default(),
                };
                for (&owner, &relation) in &owners {
                    if let Some(d) = self.document(&Key::Define(owner, key.clone()))? {
                        if let Some(relation) = relation
                            && witnesses.len() <= 128
                        {
                            witnesses.entry((owner, key.clone())).or_insert_with(|| {
                                ConceptUse::Filter {
                                    concept: owner,
                                    field: key.clone(),
                                    member: id,
                                    relation,
                                }
                            });
                        }
                        field.definitions.push(d);
                    }
                }
                field.validate()?;
                match field.matches(condition) {
                    Some(false) => continue 'candidate,
                    None => unknown = true,
                    Some(true) => (),
                }
            }
            if unknown {
                self.answer.unknown.push(id)
            } else {
                self.answer.nodes.push(card)
            }
        }
        Ok(())
    }
    fn details(&mut self, id: Id, wiki: bool) -> Outcome<()> {
        self.answer.nodes.push(self.card(id)?);
        if wiki && let Some(doc) = self.document(&Key::Wiki(id))? {
            self.push(doc)
        }
        let mut definitions = vec![id];
        for (concept, d) in self.links(id, Direction::Outgoing, Kind::ConceptOf)? {
            self.push(d);
            if !definitions.contains(&concept) {
                definitions.push(concept);
                self.answer.nodes.push(self.card(concept)?);
            }
        }
        for owner in definitions {
            for doc in self.owned(owner, "define")? {
                let Fact::Define { field, .. } = &doc.fact else {
                    return Err(Fault::Conflict);
                };
                self.answer
                    .fields
                    .entry(field.clone())
                    .or_default()
                    .definitions
                    .push(doc);
            }
        }
        for doc in self.owned(id, "attribute")? {
            let Fact::Attribute { field, .. } = &doc.fact else {
                return Err(Fault::Conflict);
            };
            let name = field.clone();
            let value = self.reading(doc)?;
            let field = self.answer.fields.entry(name).or_default();
            field.value = value.value;
            field.valid_until = value.valid_until;
        }
        // A registered but unmeasured field is still visible as unknown,
        // even before there are enough examples to define a shared concept.
        let mut hints=self.db.prepare_cached(
            "SELECT s.signature FROM cognition_support s JOIN cognition_registered r ON s.object=r.object
             WHERE s.object=?1 AND r.observed<=?2 AND r.until>?2 ORDER BY s.signature LIMIT 128")?;
        for raw in hints.query_map(params![id, self.answer.as_of], |r| r.get::<_, String>(0))? {
            let (field, _): (String, Definition) = decode(&raw?)?;
            if self
                .p
                .fields
                .as_ref()
                .is_none_or(|fields| fields.contains(&field))
            {
                self.answer.fields.entry(field).or_default();
            }
        }
        for field in self.answer.fields.values_mut() {
            field.validate()?;
        }
        let mut stmt = self
            .db
            .prepare("SELECT agreement FROM cognition_party WHERE object=? ORDER BY agreement")?;
        for row in stmt.query_map([id], |r| r.get(0))? {
            if let Some(doc) = self.document(&Key::Agreement(row?))? {
                self.push(doc)
            }
        }
        Ok(())
    }
}

impl View<'_> {
    /// Only an explicit ongoing rule is inherited. A summary has no effect.
    fn responsibility(&mut self, id: Id) -> Outcome<(Decision, Vec<Document>)> {
        use Direction::Incoming;
        if !self.p.full_topology() {
            return Ok((Decision::Unknown, vec![]));
        }
        let mut facts = vec![];
        let before = self.blocked();
        let mut owners = BTreeSet::new();
        let mut excluded = BTreeSet::new();
        for (owner, doc) in self.links(id, Incoming, Kind::Excluded)? {
            excluded.insert(owner);
            facts.push(doc);
        }
        for (owner, doc) in self.links(id, Incoming, Kind::Owner)? {
            owners.insert(owner);
            facts.push(doc);
        }
        // An unresolved exception cannot silently become a default assignment.
        if self.blocked() > before {
            return Ok((Decision::Unknown, facts));
        }
        if owners.is_empty() {
            let mut queue = VecDeque::from([id]);
            let mut seen = HashSet::from([id]);
            while let Some(node) = queue.pop_front() {
                for (owner, d) in self.links(node, Incoming, Kind::DefaultOwner)? {
                    if !excluded.contains(&owner) {
                        owners.insert(owner);
                    }
                    facts.push(d);
                }
                for (parent, d) in self.links(node, Incoming, Kind::Member)? {
                    if seen.insert(parent) {
                        facts.push(d);
                        queue.push_back(parent);
                    }
                }
            }
        }
        if self.blocked() > before {
            return Ok((Decision::Unknown, facts));
        }
        let result = match owners.first() {
            Some(owner) if owners.len() == 1 && !excluded.contains(owner) => {
                Decision::Owner(*owner)
            }
            Some(_) => Decision::Conflict,
            None => Decision::Unknown,
        };
        Ok((result, facts))
    }
    fn owner(&mut self, id: Id) -> Outcome<()> {
        let (decision, docs) = self.responsibility(id)?;
        self.answer.nodes.push(self.card(id)?);
        if let Decision::Owner(owner) = decision
            && owner != id
        {
            self.answer.nodes.push(self.card(owner)?)
        }
        self.answer.scanned = docs.len() + self.blocked();
        for doc in docs {
            self.push(doc)
        }
        self.answer.decision = Some(decision);
        Ok(())
    }
    fn team(&mut self, owner: Id, limit: usize) -> Outcome<()> {
        if !(1..=512).contains(&limit) {
            return Err(Fault::Invalid("limit"));
        }
        if !self.p.full_topology() {
            self.answer.decision = Some(Decision::Unknown);
            return Ok(());
        }
        let mut candidates = BTreeSet::new();
        let mut groups = VecDeque::new();
        let mut seen = HashSet::new();
        for (node, d) in self.links(owner, Direction::Outgoing, Kind::Owner)? {
            candidates.insert(node);
            self.bound(&d);
        }
        for (node, d) in self.links(owner, Direction::Outgoing, Kind::DefaultOwner)? {
            groups.push_back(node);
            self.bound(&d);
        }
        while let Some(group) = groups.pop_front() {
            if !seen.insert(group) {
                continue;
            }
            for (member, d) in self.links(group, Direction::Outgoing, Kind::Member)? {
                self.bound(&d);
                if matches!(self.card(member)?.class, Class::Group) {
                    groups.push_back(member);
                } else {
                    candidates.insert(member);
                }
            }
        }
        for id in candidates {
            let (decision, docs) = self.responsibility(id)?;
            self.answer.scanned += 1;
            for d in docs {
                self.bound(&d)
            }
            if decision != Decision::Owner(owner) {
                continue;
            }
            if self.answer.nodes.len() == limit {
                self.answer.truncated = true;
                break;
            }
            self.answer.nodes.push(self.card(id)?);
        }
        if self.blocked() > 0 {
            self.answer.decision = Some(Decision::Unknown);
        }
        Ok(())
    }

    fn follow(&mut self, state: &mut FollowState, kinds: &[Kind], budget: Budget) -> Outcome<()> {
        loop {
            let Some(&node) = state.queue.front() else {
                let Some(pivots) = state.pivots.take() else {
                    return Ok(());
                };
                state.direction = Direction::Incoming;
                state.queue = pivots;
                continue;
            };
            let kind = &kinds[state.kind];
            let row = self
                .graph
                .window(node, state.direction, Some(kind.code()), state.skip, 256)?
                .ok_or(Fault::Conflict)?;
            for edge in row.iter() {
                if !self.active(edge, Some(kind)) {
                    state.skip += 1;
                    continue;
                }
                // We finish every outgoing row before reversing. An incoming
                // link from one of those sources was therefore already sent.
                // Each row runs once per direction, including parallel links.
                let discovered = state.discovered.get(&edge.node);
                let duplicate = state.direction == Direction::Incoming
                    && discovered == Some(&Direction::Outgoing);
                if self.answer.scanned == budget.scans
                    || (!duplicate && self.answer.facts.len() == budget.output)
                {
                    self.answer.truncated = true;
                    return Ok(());
                }
                state.skip += 1;
                self.answer.scanned += 1;
                if duplicate {
                    continue;
                }
                let doc = self
                    .document(&Key::Link(edge.relation))?
                    .ok_or(Fault::Conflict)?;
                if !self.usable(&doc)? {
                    continue;
                }
                if discovered.is_none() {
                    state.discovered.insert(edge.node, state.direction);
                    self.answer.nodes.push(self.card(edge.node)?);
                    state.queue.push_back(edge.node);
                    if let Some(pivots) = &mut state.pivots {
                        pivots.push_back(edge.node);
                    }
                }
                self.push(doc);
            }
            if row.len() < 256 {
                state.skip = 0;
                state.kind += 1;
                if state.kind == kinds.len() {
                    state.queue.pop_front();
                    state.kind = 0;
                }
            }
        }
    }
    fn impact(&mut self, id: Id, budget: Budget) -> Outcome<()> {
        self.answer.nodes.push(self.card(id)?);
        self.follow(
            &mut FollowState::new(id, Direction::Incoming, false),
            &[Kind::Requires, Kind::HostedOn],
            budget,
        )?;
        let proof=self.db.query_row("SELECT until,evidence FROM cognition_coverage WHERE node=?1 AND revision=?2 AND at<=?3 AND until>?3",
            params![id,self.answer.at.revision,self.answer.as_of],|r|Ok((r.get::<_,i64>(0)?,r.get::<_,String>(1)?))).optional()?;
        let complete = if !self.answer.truncated
            && self.blocked() == 0
            && self.p.full_topology()
            && let Some((until, evidence)) = proof
        {
            self.answer.until = self.answer.until.min(until);
            if self.p.evidence {
                self.answer.coverage = Some(evidence)
            }
            true
        } else {
            false
        };
        self.answer.coverage_complete = Some(complete);
        self.answer.decision = Some(if self.answer.nodes.len() > 1 {
            Decision::Affected
        } else if complete {
            Decision::NoneInScope
        } else {
            Decision::Unknown
        });
        Ok(())
    }
    fn bound(&mut self, d: &Document) {
        if let Fact::Link { until: Some(t), .. } = d.fact {
            self.answer.until = self.answer.until.min(t)
        }
    }
}

impl Kernel {
    /// The host independently verified completeness, including active tasks,
    /// alternate routes and indirect dependencies. A query cannot certify itself.
    pub fn attest_coverage(
        &mut self,
        object: Id,
        revision: i64,
        now: i64,
        until: i64,
        evidence: &str,
    ) -> Outcome<()> {
        let tx = self.store.db.transaction()?;
        if super::storage::revision(&tx)? != revision {
            return Err(Fault::Stale);
        }
        if now >= until || !label(evidence) || fetch(&tx, &Key::Object(object))?.is_none() {
            return Err(Fault::Invalid("coverage"));
        }
        let count=tx.execute("INSERT INTO cognition_coverage VALUES(?,?,?,?,?) ON CONFLICT(node) DO UPDATE SET
                revision=excluded.revision,at=excluded.at,until=excluded.until,evidence=excluded.evidence
                WHERE excluded.at>cognition_coverage.at OR excluded.revision>cognition_coverage.revision",
            params![object,revision,now,until,evidence])?;
        if count != 1 {
            return Err(Fault::Stale);
        }
        tx.commit()?;
        Ok(())
    }
}

impl View<'_> {
    fn active(&self, edge: &super::Neighbor, kind: Option<&Kind>) -> bool {
        if !self.p.sees(edge.node) || !self.p.relation(edge.relation) {
            return false;
        }
        let guard = self.guards.get(&edge.relation);
        if let Some((Some(end), _)) = guard
            && *end <= self.answer.as_of
        {
            return false;
        }
        match kind {
            Some(Kind::Related(label)) => {
                guard.is_some_and(|(_, name)| name.as_ref() == Some(label))
            }
            _ => true,
        }
    }

    // The registered route only decodes the displayed prefix and suffix.
    // With evidence checks even omitted steps must support the conclusion.
    fn route(&mut self, from: Id, to: Id, plan: RoutePlan, budget: Budget) -> Outcome<()> {
        let reverse = matches!(plan, RoutePlan::Dependencies { reverse: true });
        let (start, goal) = if reverse { (to, from) } else { (from, to) };
        let (direction, kind) = match &plan {
            RoutePlan::Via(via) => (via.direction, via.kind.as_ref()),
            RoutePlan::Dependencies { reverse: true } => (Direction::Incoming, None),
            RoutePlan::Dependencies { reverse: false } => (Direction::Outgoing, None),
        };
        let mut queue = VecDeque::from([start]);
        let mut parent = HashMap::from([(start, (start, 0))]);
        self.answer.nodes.push(self.card(from)?);
        'search: while let Some(node) = queue.pop_front() {
            if node == goal {
                break;
            }
            let mut offset = 0;
            loop {
                let row = self
                    .graph
                    .window(node, direction, kind.map(Kind::code), offset, 256)?
                    .ok_or(Fault::Conflict)?;
                for edge in row.iter() {
                    if matches!(plan, RoutePlan::Dependencies { .. })
                        && !DEPENDENCY_KINDS.iter().any(|k| k.code() == edge.kind)
                    {
                        continue;
                    }
                    if !self.active(edge, kind) {
                        continue;
                    }
                    if self.answer.scanned == budget.scans {
                        self.answer.decision = Some(Decision::Unknown);
                        self.answer.truncated = true;
                        return Ok(());
                    }
                    self.answer.scanned += 1;
                    if self.current.is_some() {
                        let doc = self
                            .document(&Key::Link(edge.relation))?
                            .ok_or(Fault::Conflict)?;
                        if !self.usable(&doc)? {
                            continue;
                        }
                    }
                    if let std::collections::hash_map::Entry::Vacant(slot) = parent.entry(edge.node)
                    {
                        slot.insert((node, edge.relation));
                        if edge.node == goal {
                            break 'search;
                        }
                        queue.push_back(edge.node);
                    }
                }
                if row.len() < 256 {
                    break;
                }
                offset += row.len();
            }
        }
        if !parent.contains_key(&goal) {
            self.answer.decision = Some(if self.blocked() > 0 {
                Decision::Unknown
            } else {
                Decision::NoPathInScope
            });
            return Ok(());
        }
        let mut route = vec![];
        let mut at = goal;
        while at != start {
            let (prev, relation) = parent[&at];
            if let Some((Some(t), _)) = self.guards.get(&relation) {
                self.answer.until = self.answer.until.min(*t);
            }
            route.push(if reverse {
                (at, relation, prev)
            } else {
                (prev, relation, at)
            });
            at = prev;
        }
        if !reverse {
            route.reverse();
        }
        let omitted = route.len().saturating_sub(budget.output);
        let start = budget.output.div_ceil(2);
        let mut shown = HashSet::from([from]);
        for (index, (src, relation, dst)) in route.iter().enumerate() {
            if index >= start && index < start + omitted {
                continue;
            }
            for id in [*src, *dst] {
                if shown.insert(id) {
                    self.answer.nodes.push(self.card(id)?);
                }
            }
            let d = self
                .document(&Key::Link(*relation))?
                .ok_or(Fault::Conflict)?;
            self.push(d);
        }
        if !shown.contains(&to) {
            self.answer.nodes.push(self.card(to)?);
        }
        self.answer.decision = Some(Decision::Connected {
            hops: route.len(),
            omitted,
        });
        Ok(())
    }
}
