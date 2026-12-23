//! Project a bounded, authorized neighborhood. A display bundle is never a Fact.
use super::*;
use crate::cognition::{RankedLevel, levels};

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Projection {
    pub focus: Reference,
    pub depth: usize,
    pub budget: Budget,
    #[serde(default)]
    pub folded: BTreeSet<Id>,
}

#[derive(Debug, Serialize)]
pub struct Bundle {
    pub source: Id,
    pub target: Id,
    pub kind: Kind,
    pub count: usize,
}

#[derive(Debug, Serialize)]
pub struct Scene {
    pub focus: Id,
    pub view: Answer,
    pub levels: Vec<RankedLevel>,
    pub folded: BTreeSet<Id>,
    pub bundles: Vec<Bundle>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "op", rename_all = "snake_case", deny_unknown_fields)]
pub enum Question {
    Owner { object: Reference },
    Impact { object: Reference, budget: Budget },
}

#[derive(Debug, Serialize)]
pub struct Comparison {
    pub before: Answer,
    /// Hypothetical values. References remain pinned to the baseline revision.
    pub after: Answer,
    pub needs_confirmation: bool,
}

impl Kernel {
    pub fn levels(&self, ctx: &Context<'_>) -> Outcome<(Stamp, Vec<RankedLevel>)> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        if !p.full_topology() {
            return Err(Fault::Denied);
        }
        let levels = levels::rank(levels::catalog(&tx)?)?;
        Ok((at, levels))
    }

    pub fn project(&self, ctx: &Context<'_>, q: &Projection) -> Outcome<Scene> {
        q.budget.check()?;
        if q.depth > 64 || q.folded.len() > 256 {
            return Err(Fault::Invalid("projection size"));
        }
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        let mut view = View {
            current: None,
            db: &tx,
            graph: &self.store.graph,
            guards: &self.guards,
            answer: Answer::empty(at, ctx.now, p.until),
            p,
        };
        view.check(&q.focus)?;
        view.neighborhood(q)?;
        let read = view.answer.nodes.iter().map(|n| n.id).collect();
        let scene = view.fold(q)?;
        journal::record(
            &tx,
            ctx,
            scene.view.at.revision,
            &Event::Lookup {
                objects: read,
                purpose: Some(journal::LookupPurpose::Browse),
            },
        )?;
        tx.commit()?;
        Ok(scene)
    }

    /// Both reads use one transaction and the original principal, never a
    /// separately authorized preview database. Nothing is published or logged.
    pub fn simulate(
        &self,
        ctx: &Context<'_>,
        batch: &Batch,
        question: &Question,
    ) -> Outcome<Comparison> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        let run =
            |graph: &Graph, guards: &HashMap<Id, Guard>, candidate: bool| -> Outcome<Answer> {
                let mut view = View {
                    current: None,
                    db: &tx,
                    graph,
                    guards,
                    p: p.clone(),
                    answer: Answer::empty(at.clone(), ctx.now, p.until),
                };
                match question {
                    Question::Owner { object } => {
                        view.check(object)?;
                        view.owner(object.id)?;
                    }
                    Question::Impact { object, budget } => {
                        budget.check()?;
                        view.check(object)?;
                        view.impact(object.id, *budget)?;
                        // Coverage was only verified for the committed graph.
                        if candidate {
                            view.answer.coverage = None;
                            view.answer.coverage_complete = Some(false);
                            if view.answer.decision == Some(Decision::NoneInScope) {
                                view.answer.decision = Some(Decision::Unknown);
                            }
                        }
                    }
                }
                Ok(view.answer)
            };
        let before = run(&self.store.graph, &self.guards, false)?;
        let (preview, update) = prepare(&tx, &self.store.graph, ctx, batch, &at, &p)?;
        let mut graph = self.store.graph.clone();
        update.publish(&mut graph);
        let mut guards = self.guards.clone();
        for e in &batch.changes {
            if let Key::Link(id) = e.key() {
                guards.remove(&id);
                if let Edit::Put(f) = e
                    && let Some(g) = guard(f)
                {
                    guards.insert(id, g);
                }
            }
        }
        let after = run(&graph, &guards, true)?;
        tx.rollback()?;
        Ok(Comparison {
            before,
            after,
            needs_confirmation: preview.needs_confirmation,
        })
    }
}

impl View<'_> {
    fn neighborhood(&mut self, q: &Projection) -> Outcome<()> {
        let root = q.focus.id;
        let mut queue = VecDeque::from([(root, 0)]);
        let mut nodes = BTreeSet::from([root]);
        let mut visited = HashSet::new();
        let limit = q.budget.output;
        self.answer.nodes.push(self.card(root)?);
        while let Some((id, d)) = queue.pop_front() {
            if q.depth == 0 {
                continue;
            }
            // Breadth-first ordering means all identities on the last ring
            // are known. Include their mutual links without growing the ring.
            let boundary = d == q.depth;
            for dir in [Direction::Outgoing, Direction::Incoming] {
                if boundary && dir == Direction::Incoming {
                    continue;
                }
                let mut offset = 0;
                loop {
                    let row = self
                        .graph
                        .window(id, dir, None, offset, 128)?
                        .ok_or(Fault::Conflict)?;
                    for edge in row.iter() {
                        if !self.active(edge, None) || !visited.insert(edge.relation) {
                            continue;
                        }
                        if self.answer.scanned == q.budget.scans {
                            self.answer.truncated = true;
                            return Ok(());
                        }
                        self.answer.scanned += 1;
                        if boundary && !nodes.contains(&edge.node) {
                            continue;
                        }
                        if self.answer.facts.len() == limit {
                            self.answer.truncated = true;
                            return Ok(());
                        }
                        if nodes.insert(edge.node) {
                            if nodes.len() > limit + 1 {
                                self.answer.truncated = true;
                                return Ok(());
                            }
                            self.answer.nodes.push(self.card(edge.node)?);
                            queue.push_back((edge.node, d + 1));
                        }
                        let doc = self
                            .document(&Key::Link(edge.relation))?
                            .ok_or(Fault::Conflict)?;
                        self.push(doc);
                    }
                    if row.len() < 128 {
                        break;
                    }
                    offset += row.len();
                }
            }
            let mut stmt = self.db.prepare_cached(
                "SELECT agreement FROM cognition_party WHERE object=? ORDER BY agreement",
            )?;
            for row in stmt.query_map([id], |r| r.get::<_, Id>(0))? {
                let rel = row?;
                if !self.p.relation(rel) || !visited.insert(rel) {
                    continue;
                }
                let Some(doc) = self.document(&Key::Agreement(rel))? else {
                    continue;
                };
                let extra: BTreeSet<_> = doc
                    .fact
                    .objects()
                    .into_iter()
                    .filter(|i| !nodes.contains(i))
                    .collect();
                if boundary && !extra.is_empty() {
                    if self.answer.scanned == q.budget.scans {
                        self.answer.truncated = true;
                        return Ok(());
                    }
                    self.answer.scanned += 1;
                    continue;
                }
                if self.answer.scanned == q.budget.scans
                    || self.answer.facts.len() == limit
                    || nodes.len() + extra.len() > limit + 1
                {
                    self.answer.truncated = true;
                    return Ok(());
                }
                self.answer.scanned += 1;
                for n in extra {
                    nodes.insert(n);
                    self.answer.nodes.push(self.card(n)?);
                    queue.push_back((n, d + 1));
                }
                self.push(doc);
            }
        }
        Ok(())
    }

    fn fold(mut self, q: &Projection) -> Outcome<Scene> {
        let mut folded = BTreeSet::new();
        let mut members: BTreeMap<Id, Vec<Id>> = BTreeMap::new();
        let mut pinned = BTreeSet::from([q.focus.id]);
        for n in &self.answer.nodes {
            if n.class == Class::Group && q.folded.contains(&n.id) {
                folded.insert(n.id);
            }
        }
        for d in &self.answer.facts {
            match &d.fact {
                Fact::Link {
                    source,
                    kind: Kind::Member,
                    target,
                    ..
                } => members.entry(*source).or_default().push(*target),
                Fact::Link {
                    source,
                    kind: Kind::Owner | Kind::Excluded,
                    target,
                    ..
                } => {
                    pinned.extend([*source, *target]);
                }
                Fact::Agreement { parties, .. } => pinned.extend(parties.iter().map(|p| p.object)),
                _ => (),
            }
        }
        let mut reps: BTreeMap<Id, Id> = BTreeMap::new();
        // Keep a member on screen if two collapsed groups would both claim
        // its relationship. No arbitrary choice of a new owner or location.
        let mut ambiguous = BTreeSet::new();
        for group in &folded {
            let mut queue = VecDeque::from([*group]);
            let mut seen = BTreeSet::from([*group]);
            while let Some(node) = queue.pop_front() {
                for &child in members.get(&node).into_iter().flatten() {
                    if !seen.insert(child) || pinned.contains(&child) || folded.contains(&child) {
                        continue;
                    }
                    if reps.insert(child, *group).is_some() {
                        ambiguous.insert(child);
                    }
                    queue.push_back(child);
                }
            }
        }
        for id in ambiguous {
            reps.remove(&id);
        }
        // A visible exception may be just outside the exploration radius.
        // Look only at the two relevant kinds before hiding a candidate.
        for id in reps.keys().copied().collect::<Vec<_>>() {
            for kind in [Kind::Owner, Kind::Excluded] {
                let mut offset = 0;
                loop {
                    let row = self
                        .graph
                        .window(id, Direction::Incoming, Some(kind.code()), offset, 64)?
                        .ok_or(Fault::Conflict)?;
                    if let Some(e) = row.iter().find(|e| self.active(e, Some(&kind))) {
                        let d = self
                            .document(&Key::Link(e.relation))?
                            .ok_or(Fault::Conflict)?;
                        self.bound(&d);
                        reps.remove(&id);
                        break;
                    }
                    if row.len() < 64 {
                        break;
                    }
                    offset += row.len();
                }
                if !reps.contains_key(&id) {
                    break;
                }
            }
        }
        let mut summaries = BTreeMap::new();
        self.answer.nodes.retain(|n| !reps.contains_key(&n.id));
        self.answer.facts.retain(|d| {
            let Fact::Link {
                source,
                target,
                kind,
                ..
            } = &d.fact
            else {
                return true;
            };
            let a = reps.get(source).unwrap_or(source);
            let b = reps.get(target).unwrap_or(target);
            if source == a && target == b {
                return true;
            }
            if a != b && !matches!(kind, Kind::Member | Kind::ConceptOf) {
                *summaries.entry((*a, *b, kind.clone())).or_insert(0usize) += 1;
            }
            false
        });
        let bundles = summaries
            .into_iter()
            .map(|((source, target, kind), count)| Bundle {
                source,
                target,
                kind,
                count,
            })
            .collect();
        let ids = self
            .answer
            .nodes
            .iter()
            .flat_map(|n| n.layers.iter().cloned())
            .collect();
        let levels = levels::selected(self.db, &self.p, ids)?;
        Ok(Scene {
            focus: q.focus.id,
            view: self.answer,
            levels,
            folded,
            bundles,
        })
    }
}
