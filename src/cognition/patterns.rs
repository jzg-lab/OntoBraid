//! One-hop structural evidence only. No names, IDs or degrees in a signature.
//! A repeated shape does not establish a concept, resilience or authorization.
use super::*;
use crate::cognition::{Neighbor, storage::Update};

const EDGES: [Kind; 6] = [
    Kind::HasCopy,
    Kind::HostedOn,
    Kind::Relay,
    Kind::Builds,
    Kind::Requires,
    Kind::Owner,
];
const PER_CENTER: usize = 4096;
const EXAMPLES: usize = 6;
const WITNESSES: usize = 4;

#[derive(Debug, Serialize)]
pub struct PatternScope {
    pub at: Stamp,
    pub centers: Vec<Id>,
    pub truncated: bool,
}

#[derive(Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct PatternRequest {
    pub at: Stamp,
    /// Explicit authorized centers. Their direct neighbors can lie outside this list.
    pub centers: Vec<Id>,
    /// Logical visible incidences (including cache hits), and returned link references.
    pub budget: Budget,
}

#[derive(Debug, Clone, Deserialize, Serialize, PartialEq, Eq, PartialOrd, Ord)]
pub struct Shape {
    pub center: String,
    pub direction: Direction,
    pub kind: Kind,
    pub neighbor: String,
}

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct PatternNode {
    pub id: Id,
    #[serde(skip_serializing_if = "String::is_empty")]
    pub name: String,
}

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct Witness {
    pub node: PatternNode,
    pub relation: Id,
}

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct PatternExample {
    pub center: PatternNode,
    pub participants: usize,
    pub neighbors: Vec<Witness>,
}

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct Pattern {
    pub shape: Shape,
    pub count: usize,
    pub examples: Vec<PatternExample>,
}

#[derive(Debug, Serialize)]
pub struct PatternReport {
    pub at: Stamp,
    pub as_of: i64,
    pub until: i64,
    pub centers: usize,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub omitted: Option<Id>,
    pub scanned: usize,
    pub reused_scans: usize,
    pub refreshed: usize,
    pub output: usize,
    /// Centers whose counts are lower bounds or whose rows were never visited.
    pub incomplete: Vec<Id>,
    /// At least one shape, example or witness did not fit in the bounded response.
    pub sampled: bool,
    pub patterns: Vec<Pattern>,
}

struct Group {
    participants: usize,
    witnesses: Vec<(Id, Id)>,
}

struct Row {
    from: i64,
    until: i64,
    scanned: usize,
    complete: bool,
    groups: BTreeMap<Shape, Group>,
}

/// One bounded working set per kernel. Never persisted or shared with other
/// identities. Only complete rows survive. Names are read at the new revision.
#[derive(Default)]
pub(in crate::cognition) struct PatternCache {
    owner: Option<(String, i64, String)>,
    rows: BTreeMap<Id, Row>,
}

impl PatternCache {
    pub(in crate::cognition) fn invalidate(&mut self, update: &Update) {
        match update {
            Update::Rebuilt(_) => self.rows.clear(),
            Update::Patch(rows) => {
                for (_, id) in rows.keys() {
                    self.rows.remove(id);
                }
            }
        }
    }
}

impl Kernel {
    /// Host only. Recent edits select a bounded cohort for comparison across
    /// small imports. Both sides of a removal or retargeting are considered.
    /// The history never substitutes for live adjacency or grants.
    pub fn recent_centers(&self, ctx: &Context<'_>, limit: usize) -> Outcome<PatternScope> {
        if !(2..=512).contains(&limit) {
            return Err(Fault::Invalid("pattern scope"));
        }
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        journal::review_access(&p)?;
        let mut scope = PatternScope {
            at,
            centers: vec![],
            truncated: false,
        };
        let mut seen = BTreeSet::new();
        let mut stmt = tx.prepare_cached(
            "SELECT delta FROM cognition_history
            WHERE json_type(k,'$.link')='integer' ORDER BY revision DESC,k DESC LIMIT 1025",
        )?;
        let mut rows = stmt.query([])?;
        let mut scanned = 0;
        while let Some(row) = rows.next()? {
            if scanned == 1024 {
                scope.truncated = true;
                break;
            }
            scanned += 1;
            let edit: Delta = decode(&row.get::<_, String>(0)?)?;
            let mut endpoints = vec![];
            for d in edit.after.into_iter().chain(edit.before) {
                if let Fact::Link {
                    source,
                    kind,
                    target,
                    ..
                } = d.fact
                    && structural(&kind)
                {
                    for id in [source, target] {
                        if seen.insert(id)
                            && matches!(
                                fetch(&tx, &Key::Object(id))?.map(|d| d.fact),
                                Some(Fact::Object {
                                    class: Class::Entity(_),
                                    ..
                                })
                            )
                        {
                            endpoints.push(id);
                        }
                    }
                }
            }
            if scope.centers.len() + endpoints.len() > limit {
                scope.truncated = true;
                break;
            }
            scope.centers.extend(endpoints);
        }
        Ok(scope)
    }

    pub fn patterns(&mut self, ctx: &Context<'_>, q: &PatternRequest) -> Outcome<PatternReport> {
        self.scan_patterns(ctx, q, None)
    }

    /// Hypothetical reads only. An omitted edge never enters the live cache or a review.
    pub fn patterns_without(
        &mut self,
        ctx: &Context<'_>,
        q: &PatternRequest,
        relation: Id,
    ) -> Outcome<PatternReport> {
        self.scan_patterns(ctx, q, Some(relation))
    }

    fn scan_patterns(
        &mut self,
        ctx: &Context<'_>,
        q: &PatternRequest,
        omitted: Option<Id>,
    ) -> Outcome<PatternReport> {
        q.budget.check()?;
        if !(1..=512).contains(&q.centers.len()) {
            return Err(Fault::Invalid("pattern centers"));
        }
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        if q.at != at {
            return Err(Fault::Stale);
        }
        let owner = (at.subject.clone(), at.policy, ctx.task.to_owned());
        let view = View {
            current: None,
            db: &tx,
            graph: &self.store.graph,
            guards: &self.guards,
            answer: Answer::empty(at.clone(), ctx.now, p.until),
            p,
        };
        let mut cache = std::mem::take(&mut self.patterns);
        // Cache hit counts must not disclose writes outside a restricted scope.
        let reusable = view.p.full_topology();
        if !reusable || cache.owner.as_ref() != Some(&owner) {
            cache.rows.clear();
        }
        let mut classes = HashMap::new();
        let mut centers = BTreeSet::new();
        for &id in &q.centers {
            if cache.rows.contains_key(&id) || view.entity_kind(id, &mut classes)?.is_some() {
                centers.insert(id);
            }
        }
        let mut until = view.p.until;
        let mut touched = vec![];
        if let Some(relation) = omitted {
            let Some(Document {
                fact:
                    Fact::Link {
                        source,
                        target,
                        until: expires,
                        ..
                    },
                ..
            }) = view.document(&Key::Link(relation))?
            else {
                return Err(Fault::Denied);
            };
            touched = vec![source, target];
            if !touched.iter().any(|id| centers.contains(id)) {
                return Err(Fault::Denied);
            }
            if let Some(end) = expires {
                until = until.min(end);
            }
        }
        let mut report = PatternReport {
            at,
            as_of: ctx.now,
            until,
            omitted,
            centers: centers.len(),
            scanned: 0,
            reused_scans: 0,
            refreshed: 0,
            output: 0,
            incomplete: vec![],
            sampled: false,
            patterns: vec![],
        };
        let mut rows = BTreeMap::new();
        for &id in &centers {
            let remaining = q.budget.scans - report.scanned - report.reused_scans;
            if remaining == 0 {
                report.incomplete.push(id);
                continue;
            }
            let row = if !touched.contains(&id)
                && let Some(row) = cache.rows.remove(&id)
                && (row.from..row.until).contains(&ctx.now)
                && row.scanned <= remaining
            {
                report.reused_scans += row.scanned;
                row
            } else {
                let row = view.pattern_row(id, remaining.min(PER_CENTER), &mut classes, omitted)?;
                report.scanned += row.scanned;
                report.refreshed += 1;
                row
            };
            report.until = report.until.min(row.until);
            if !row.complete {
                report.incomplete.push(id);
            }
            rows.insert(id, row);
        }
        view.pattern_examples(&rows, q.budget.output, &mut report)?;
        let mut objects = centers;
        for sample in report.patterns.iter().flat_map(|p| &p.examples) {
            objects.extend(sample.neighbors.iter().map(|w| w.node.id));
        }
        journal::record(
            &tx,
            ctx,
            report.at.revision,
            &Event::Lookup {
                purpose: Some(journal::LookupPurpose::Browse),
                objects: objects.into_iter().collect(),
            },
        )?;
        tx.commit()?;
        rows.retain(|id, row| reusable && !touched.contains(id) && row.complete);
        for id in touched {
            if let Some(row) = cache.rows.remove(&id)
                && row.complete
            {
                rows.insert(id, row);
            }
        }
        self.patterns = PatternCache {
            owner: Some(owner),
            rows,
        };
        Ok(report)
    }
}

fn structural(kind: &Kind) -> bool {
    EDGES.contains(kind) || matches!(kind, Kind::Related(_))
}

impl View<'_> {
    fn entity_kind(
        &self,
        id: Id,
        classes: &mut HashMap<Id, Option<String>>,
    ) -> Outcome<Option<String>> {
        if let Some(kind) = classes.get(&id) {
            return Ok(kind.clone());
        }
        let Some(Document {
            fact: Fact::Object { class, .. },
            ..
        }) = self.document(&Key::Object(id))?
        else {
            return Err(Fault::Denied);
        };
        let kind = if let Class::Entity(k) = class {
            Some(k)
        } else {
            None
        };
        classes.insert(id, kind.clone());
        Ok(kind)
    }

    fn pattern_node(&self, id: Id) -> Outcome<PatternNode> {
        let Some(Document {
            fact:
                Fact::Object {
                    name,
                    class: Class::Entity(_),
                    ..
                },
            ..
        }) = self.document(&Key::Object(id))?
        else {
            return Err(Fault::Conflict);
        };
        Ok(PatternNode { id, name })
    }

    fn predicate(&self, edge: &Neighbor) -> Outcome<Option<Kind>> {
        use Kind::*;
        for kind in EDGES {
            if edge.kind == kind.code() {
                return Ok(Some(kind));
            }
        }
        if edge.kind == Related(String::new()).code() {
            let Some((_, Some(name))) = self.guards.get(&edge.relation) else {
                return Err(Fault::Conflict);
            };
            return Ok(Some(Related(name.clone())));
        }
        Ok(None)
    }

    fn pattern_row(
        &self,
        id: Id,
        limit: usize,
        classes: &mut HashMap<Id, Option<String>>,
        omitted: Option<Id>,
    ) -> Outcome<Row> {
        let mut result = Row {
            from: self.answer.as_of,
            until: self.p.until,
            scanned: 0,
            complete: true,
            groups: BTreeMap::new(),
        };
        let Some(center) = self.entity_kind(id, classes)? else {
            return Ok(result);
        };
        let mut groups: BTreeMap<Shape, BTreeMap<Id, Id>> = BTreeMap::new();
        'scan: for direction in [Direction::Outgoing, Direction::Incoming] {
            let mut skip = 0;
            loop {
                let size = 128;
                let page = self
                    .graph
                    .window(id, direction, None, skip, size)?
                    .ok_or(Fault::Conflict)?;
                for edge in page.iter() {
                    if Some(edge.relation) == omitted || !self.active(edge, None) {
                        continue;
                    }
                    if result.scanned == limit {
                        result.complete = false;
                        break 'scan;
                    }
                    result.scanned += 1;
                    if let Some((Some(end), _)) = self.guards.get(&edge.relation) {
                        result.until = result.until.min(*end);
                    }
                    if edge.node == id {
                        continue;
                    }
                    let Some(kind) = self.predicate(edge)? else {
                        continue;
                    };
                    let Some(neighbor) = self.entity_kind(edge.node, classes)? else {
                        continue;
                    };
                    let shape = Shape {
                        center: center.clone(),
                        direction,
                        kind,
                        neighbor,
                    };
                    // Edges are sorted by neighbor then ID. Parallel facts for one
                    // participant are interchangeable evidence, never extra votes.
                    groups
                        .entry(shape)
                        .or_default()
                        .entry(edge.node)
                        .or_insert(edge.relation);
                }
                if page.len() < size {
                    break;
                }
                skip += page.len();
            }
        }
        for (shape, edges) in groups {
            if edges.len() >= 2 {
                result.groups.insert(
                    shape,
                    Group {
                        participants: edges.len(),
                        witnesses: edges.into_iter().take(WITNESSES).collect(),
                    },
                );
            }
        }
        Ok(result)
    }

    fn pattern_examples(
        &self,
        rows: &BTreeMap<Id, Row>,
        budget: usize,
        report: &mut PatternReport,
    ) -> Outcome<()> {
        let mut shapes: BTreeMap<&Shape, Vec<(Id, &Group)>> = BTreeMap::new();
        for (&id, row) in rows {
            for (shape, group) in &row.groups {
                shapes.entry(shape).or_default().push((id, group));
            }
        }
        shapes.retain(|_, examples| examples.len() >= 2);
        // Reserve two independent examples with two links each before adding
        // detail. Never send a claim whose minimum evidence does not fit.
        let count = shapes.len().min(budget / 4);
        report.sampled = shapes.len() > count;
        let mut extra = budget - count * 4;
        for (shape, centers) in shapes.into_iter().take(count) {
            let mut pattern = Pattern {
                shape: shape.clone(),
                count: centers.len(),
                examples: vec![],
            };
            let n = centers.len().min(EXAMPLES).min(2 + extra / 2);
            extra -= (n - 2) * 2;
            report.sampled |= n < centers.len();
            for (id, group) in centers.into_iter().take(n) {
                let mut example = PatternExample {
                    center: self.pattern_node(id)?,
                    participants: group.participants,
                    neighbors: vec![],
                };
                let shown = group.witnesses.len().min(2 + extra);
                extra -= shown - 2;
                report.sampled |= shown < group.participants;
                for &(node, relation) in group.witnesses.iter().take(shown) {
                    example.neighbors.push(Witness {
                        node: self.pattern_node(node)?,
                        relation,
                    });
                }
                report.output += shown;
                pattern.examples.push(example);
            }
            report.patterns.push(pattern);
        }
        Ok(())
    }
}
