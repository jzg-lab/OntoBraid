//! Sparse, explicitly paged topology for a human overview. No aliases,
//! measurements, roles, text evidence, or implicit pairwise agreements.
//! A lightweight arc is only a locator. Use project/map to inspect a fact.
use super::*;
use crate::cognition::levels;

#[derive(Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct AtlasRequest {
    pub at: Stamp,
    pub after: Option<Id>,
    pub limit: usize,
}

#[derive(Debug, Serialize)]
pub struct Atlas {
    pub at: Stamp,
    pub until: i64,
    pub nodes: Vec<AtlasNode>,
    /// Only placements for this page. No descriptions or parent records.
    pub layers: Vec<AtlasLayer>,
    /// (source object, target object, relation identity), one per visible link.
    pub arcs: Vec<(Id, Id, Id)>,
    pub after: Option<Id>,
    /// Local endpoints of visible links that cross the page boundary.
    pub boundary: BTreeSet<Id>,
    pub truncated: bool,
}

#[derive(Debug, Serialize)]
pub struct AtlasLayer {
    pub name: String,
    pub depth: usize,
    pub objects: Vec<Id>,
}

#[derive(Debug, Serialize)]
pub struct AtlasNode {
    pub id: Id,
    pub class: Class,
    pub name: String,
}

impl Kernel {
    pub fn atlas(&self, ctx: &Context<'_>, q: &AtlasRequest) -> Outcome<Atlas> {
        if !(1..=4096).contains(&q.limit) {
            return Err(Fault::Invalid("atlas page size"));
        }
        let db = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&db, ctx)?;
        if q.at != at {
            return Err(Fault::Stale);
        }
        let view = View {
            current: None,
            db: &db,
            graph: &self.store.graph,
            guards: &self.guards,
            answer: Answer::empty(at.clone(), ctx.now, p.until),
            p,
        };
        if let Some(id) = q.after {
            view.check(&Reference { at: at.clone(), id })?;
        }
        let mut page = Atlas {
            at,
            until: view.p.until,
            nodes: vec![],
            layers: vec![],
            arcs: vec![],
            after: None,
            boundary: BTreeSet::new(),
            truncated: false,
        };
        {
            let mut stmt = db.prepare_cached(
                "SELECT owner,body FROM cognition_fact WHERE tag='object' AND owner>? ORDER BY owner",
            )?;
            let mut rows = stmt.query([q.after.map_or(-1, i64::from)])?;
            while let Some(row) = rows.next()? {
                let id = row.get(0)?;
                if !view.p.sees(id) {
                    continue;
                }
                if page.nodes.len() == q.limit {
                    page.after = page.nodes.last().map(|n| n.id);
                    break;
                }
                let doc: Document = decode(&row.get::<_, String>(1)?)?;
                let Fact::Object { class, name, .. } = doc.fact else {
                    return Err(Fault::Conflict);
                };
                page.nodes.push(AtlasNode { id, name, class });
            }
        }
        page.layers = view.atlas_layers(&page.nodes)?;
        view.draw_arcs(&mut page, q.after.is_some())?;
        journal::record(
            &db,
            ctx,
            page.at.revision,
            &Event::Lookup {
                purpose: Some(journal::LookupPurpose::Browse),
                objects: page.nodes.iter().map(|n| n.id).collect(),
            },
        )?;
        db.commit()?;
        Ok(page)
    }
}

impl View<'_> {
    // A partial policy only gets layer IDs through local queries. Do not
    // infer real heights from incomplete catalogs. Use the owner range index
    // once per page and retain all placements or omit the overlay as a whole.
    fn atlas_layers(&self, nodes: &[AtlasNode]) -> Outcome<Vec<AtlasLayer>> {
        if !self.p.full_topology() || nodes.is_empty() {
            return Ok(vec![]);
        }
        let mut by_layer: BTreeMap<String, Vec<Id>> = BTreeMap::new();
        let mut stmt = self.db.prepare_cached(
            "SELECT body FROM cognition_fact WHERE tag='layer' AND owner BETWEEN ? AND ? ORDER BY owner LIMIT 16385",
        )?;
        let mut rows = stmt.query([nodes[0].id, nodes[nodes.len() - 1].id])?;
        let mut count = 0;
        while let Some(row) = rows.next()? {
            let doc: Document = decode(&row.get::<_, String>(0)?)?;
            let Fact::Layer { object, layer } = doc.fact else {
                return Err(Fault::Conflict);
            };
            by_layer.entry(layer).or_default().push(object);
            count += 1;
            if count > 16384 || by_layer.len() > 256 {
                return Ok(vec![]);
            }
        }
        let ranked = levels::selected(self.db, &self.p, by_layer.keys().cloned().collect())?;
        let mut layers = Vec::new();
        for entry in ranked {
            if let Some(objects) = by_layer.remove(&entry.level.id) {
                layers.push(AtlasLayer {
                    name: entry.level.name,
                    depth: entry.depth,
                    objects,
                });
            }
        }
        Ok(layers)
    }

    fn draw_arcs(&self, page: &mut Atlas, later: bool) -> Outcome<()> {
        let ids: HashSet<_> = page.nodes.iter().map(|n| n.id).collect();
        let mut budget = 65536usize;
        for n in &page.nodes {
            for dir in [Direction::Outgoing, Direction::Incoming] {
                if dir == Direction::Incoming && !later && page.after.is_none() {
                    continue;
                }
                let mut offset = 0;
                loop {
                    let row = self
                        .graph
                        .window(n.id, dir, None, offset, 256)?
                        .ok_or(Fault::Conflict)?;
                    for edge in row.iter() {
                        if !self.active(edge, None) {
                            continue;
                        }
                        if budget == 0 {
                            page.truncated = true;
                            return Ok(());
                        }
                        budget -= 1;
                        if !ids.contains(&edge.node) {
                            page.boundary.insert(n.id);
                        } else if dir == Direction::Outgoing {
                            if page.arcs.len() == 16384 {
                                page.truncated = true;
                                return Ok(());
                            }
                            page.arcs.push((n.id, edge.node, edge.relation));
                        } else {
                            continue;
                        }
                        if let Some((Some(t), _)) = self.guards.get(&edge.relation) {
                            page.until = page.until.min(*t);
                        }
                    }
                    if row.len() < 256 {
                        break;
                    }
                    offset += row.len();
                }
            }
        }
        Ok(())
    }
}
