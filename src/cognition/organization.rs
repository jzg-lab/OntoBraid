//! A model can move a previously unclassified entity to one offered layer.
//! It cannot create a resource, change a dependency, infer ownership or edit
//! a user placement. Source data, revisions and allowed choices stay in Rust.
use super::*;

#[derive(Debug, Serialize)]
pub struct PlacementBrief {
    pub resource: Example,
    pub fields: Vec<String>,
    pub neighbors: Vec<Contact>,
    pub peers: Vec<Peer>,
    pub layers: Vec<Level>,
}

#[derive(Debug, Serialize)]
pub struct Peer {
    pub resource: Example,
    pub layer: String,
}

#[derive(Debug, Serialize)]
pub struct Contact {
    pub source: Example,
    pub relation: Kind,
    pub target: Example,
}

#[derive(Debug, Serialize, Deserialize)]
#[serde(tag = "action", rename_all = "snake_case", deny_unknown_fields)]
pub enum PlacementAdvice {
    Place { layer: String, peer: Id },
    Defer { reason: String },
}

#[derive(Debug, Serialize)]
pub struct Arrangement {
    pub object: Id,
    pub layer: Option<String>,
    pub result: String,
    pub note: String,
}

struct Plan {
    at: Stamp,
    generation: i64,
    brief: PlacementBrief,
    origin: String,
    until: i64,
    blocked: Option<&'static str>,
}

impl Kernel {
    fn placement_plan(&self, ctx: &Context<'_>, id: Id) -> Outcome<Option<Plan>> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        authorized(&p)?;
        let Some((generation, source, observed, until)) = tx
            .query_row(
                "SELECT p.generation,r.source,r.observed,r.until FROM cognition_placement p
             JOIN cognition_registered r ON p.object=r.object WHERE p.object=? AND p.pending=1",
                [id],
                |r| {
                    Ok((
                        r.get::<_, i64>(0)?,
                        r.get::<_, String>(1)?,
                        r.get::<_, i64>(2)?,
                        r.get::<_, i64>(3)?,
                    ))
                },
            )
            .optional()?
        else {
            return Ok(None);
        };
        let origin = format!("registry/{source}");
        let mut fields = Vec::new();
        let mut q = tx.prepare(
            "SELECT signature FROM cognition_support WHERE object=? ORDER BY signature LIMIT 12",
        )?;
        for row in q.query_map([id], |r| r.get::<_, String>(0))? {
            fields.push(decode::<(String, Definition)>(&row?)?.0);
        }
        let mut neighbors = Vec::new();
        let mut until = until.min(p.until);
        let mut q = tx.prepare(
            "SELECT id FROM graph_edge WHERE (source=?1 OR target=?1)
             AND kind IN (?2,?3,?4,?5,?6) ORDER BY id LIMIT 9",
        )?;
        let mut incomplete = false;
        for row in q.query_map(
            [
                id,
                Kind::HasCopy.code(),
                Kind::HostedOn.code(),
                Kind::Requires.code(),
                Kind::Builds.code(),
                Kind::Relay.code(),
            ],
            |r| r.get::<_, Id>(0),
        )? {
            let Some(d) = fetch(&tx, &Key::Link(row?))? else {
                return Err(Fault::Conflict);
            };
            if !d.fact.live(ctx.now) {
                continue;
            }
            if let Fact::Link {
                source,
                kind,
                target,
                until: end,
                ..
            } = d.fact
                && matches!(
                    kind,
                    Kind::HasCopy | Kind::HostedOn | Kind::Requires | Kind::Relay | Kind::Builds
                )
            {
                if let Some(t) = end {
                    until = until.min(t)
                }
                if neighbors.len() == 8 {
                    incomplete = true;
                    break;
                }
                neighbors.push(Contact {
                    source: object(&tx, source)?,
                    relation: kind,
                    target: object(&tx, target)?,
                });
            }
        }
        // Limit placements to independently located peers playing the same
        // role towards the same neighbor. A past model guess cannot bootstrap
        // more guesses. No fact, entitlement or dependency is copied.
        let mut shared: Option<BTreeSet<Id>> = None;
        for contact in &neighbors {
            let (other, dir) = if contact.target.id == id {
                (contact.source.id, crate::cognition::Direction::Outgoing)
            } else {
                (contact.target.id, crate::cognition::Direction::Incoming)
            };
            let row = self
                .store
                .graph
                .window(other, dir, Some(contact.relation.code()), 0, 33)?
                .ok_or(Fault::Conflict)?;
            if row.len() > 32 {
                incomplete = true;
                break;
            }
            let mut matches = BTreeSet::new();
            for edge in row.iter().filter(|e| e.node != id) {
                if let Some(doc) = fetch(&tx, &Key::Link(edge.relation))?
                    && doc.fact.live(ctx.now)
                {
                    if let Fact::Link { until: Some(t), .. } = doc.fact {
                        until = until.min(t)
                    }
                    matches.insert(edge.node);
                }
            }
            shared = Some(match shared {
                Some(prior) => prior.intersection(&matches).copied().collect(),
                None => matches,
            });
        }
        let mut layers = Vec::new();
        let mut peers = Vec::new();
        let mut offered = BTreeSet::new();
        let mut locations=tx.prepare("SELECT f.body,g.origin,g.revision FROM cognition_fact f
            LEFT JOIN cognition_generated g ON f.k=g.k WHERE f.tag='layer' AND f.owner=? ORDER BY f.k LIMIT 9")?;
        'peers: for peer in shared.unwrap_or_default() {
            let mut rows = locations.query([peer])?;
            while let Some(r) = rows.next()? {
                let doc: Document = decode(&r.get::<_, String>(0)?)?;
                let Fact::Layer { layer, .. } = doc.fact else {
                    return Err(Fault::Conflict);
                };
                if layer == "resources"
                    || layer == "organization"
                    || r.get::<_, Option<String>>(1)?.as_deref() == Some("placement")
                        && r.get::<_, i64>(2)? == doc.revision
                {
                    continue;
                }
                let Some(Document {
                    fact: Fact::Level { mut level },
                    ..
                }) = fetch(&tx, &Key::Level(layer.clone()))?
                else {
                    continue;
                };
                if offered.insert(layer.clone()) {
                    level.parents.clear();
                    layers.push(level);
                }
                peers.push(Peer {
                    resource: object(&tx, peer)?,
                    layer,
                });
                if peers.len() > 8 {
                    incomplete = true;
                    break 'peers;
                }
            }
        }
        let key = Key::Layer(id, "resources".into());
        let unchanged = fetch(&tx, &key)?.is_some_and(|doc| doc.revision > 0)
            && tx.query_row(
                "SELECT (SELECT count(*) FROM cognition_fact WHERE tag='layer' AND owner=?1)=1
             AND EXISTS(SELECT 1 FROM cognition_generated WHERE k=?2 AND origin=?3
             AND revision=(SELECT max(revision) FROM cognition_history WHERE k=?2))",
                params![id, key.encode(), origin],
                |r| r.get::<_, bool>(0),
            )?;
        let blocked = if !unchanged {
            Some("保留人工分层")
        } else if observed > ctx.now || until <= ctx.now {
            Some("登记已过期")
        } else if incomplete {
            Some("候选超出局部范围，暂不自动分层")
        } else if layers.is_empty() {
            Some("还没有适用的层级")
        } else if layers.len() > 1 {
            Some("相同角色跨越多个层级，等待更多独立联系")
        } else if neighbors
            .iter()
            .map(|n| (n.source.id, &n.relation, n.target.id))
            .collect::<BTreeSet<_>>()
            .len()
            < 2
        {
            Some("只有一条共同联系，等待进一步核实")
        } else {
            None
        };
        let brief = PlacementBrief {
            resource: object(&tx, id)?,
            fields,
            neighbors,
            peers,
            layers,
        };
        Ok(Some(Plan {
            at,
            generation,
            brief,
            origin,
            until,
            blocked,
        }))
    }

    fn arrange(
        &mut self,
        ctx: &Context<'_>,
        plan: Plan,
        advice: PlacementAdvice,
    ) -> Outcome<Arrangement> {
        let id = plan.brief.resource.id;
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        authorized(&p)?;
        if at != plan.at || plan.blocked.is_none() && ctx.now >= plan.until {
            return Err(Fault::Stale);
        }
        let mut builder = Build::new(&tx, "placement".into())?;
        let (result, note, target) = match advice {
            PlacementAdvice::Place { layer, peer } => {
                if plan.blocked.is_some()
                    || !plan
                        .brief
                        .peers
                        .iter()
                        .any(|p| p.resource.id == peer && p.layer == layer)
                    || !plan.brief.layers.iter().any(|l| l.id == layer)
                {
                    return Err(Fault::Denied);
                }
                builder.offer(Fact::Layer {
                    object: id,
                    layer: layer.clone(),
                })?;
                if builder.retained.is_empty() {
                    builder.retire(Key::Layer(id, "resources".into()), &plan.origin)?;
                    let links = plan
                        .brief
                        .neighbors
                        .iter()
                        .map(|n| format!("{} {:?} {}", n.source.id, n.relation, n.target.id))
                        .collect::<Vec<_>>()
                        .join("，");
                    (
                        "placed",
                        format!("与对象 {peer} 同层，已核对 {links}"),
                        Some(layer),
                    )
                } else {
                    ("manual_exception", "保留人工分层".into(), None)
                }
            }
            PlacementAdvice::Defer { reason } if label(&reason) => ("unknown", reason, None),
            _ => return Err(Fault::Invalid("placement decision")),
        };
        let (report, staged) = builder.stage(self, &tx, ctx, at, format!("placement #{id}"))?;
        if tx.execute(
            "UPDATE cognition_placement SET pending=0,result=?,note=?
            WHERE object=? AND generation=? AND pending=1",
            params![result, note, id, plan.generation],
        )? != 1
        {
            return Err(Fault::Stale);
        }
        tx.execute("INSERT INTO cognition_reviews(task,actor,at,signature,revision,outcome,note) VALUES(?,?,?,?,?,?,?)",
            params![ctx.task,ctx.subject,ctx.now,encode(&("placement",id))?,report.at.revision,result,note])?;
        tx.commit()?;
        if let Some((update, batch)) = staged {
            self.publish(update, &batch)
        }
        Ok(Arrangement {
            object: id,
            layer: target,
            result: result.into(),
            note,
        })
    }

    pub(super) fn organize(
        &mut self,
        ctx: &mut Context<'_>,
        limits: Limits,
        now: &mut impl FnMut() -> i64,
        curator: &mut impl Curator,
        report: &mut Governance,
    ) -> Outcome<()> {
        let ids = self
            .store
            .db
            .prepare(
                "SELECT object FROM cognition_placement WHERE pending=1 ORDER BY object LIMIT ?",
            )?
            .query_map([limits.topics.saturating_sub(report.outcomes.len())], |r| {
                r.get::<_, Id>(0)
            })?
            .collect::<rusqlite::Result<Vec<_>>>()?;
        for id in ids {
            ctx.now = ctx.now.max(now());
            let Some(plan) = self.placement_plan(ctx, id)? else {
                continue;
            };
            let advice = if let Some(msg) = plan.blocked {
                PlacementAdvice::Defer { reason: msg.into() }
            } else {
                if report.calls >= limits.calls {
                    break;
                }
                report.calls += 1;
                let reply = curator.place(&plan.brief)?;
                ctx.now = ctx.now.max(now());
                reply
            };
            report.placements.push(self.arrange(ctx, plan, advice)?);
        }
        Ok(())
    }
}

pub(super) fn revisit(db: &Connection, id: Id) -> Outcome<()> {
    db.execute(
        "UPDATE cognition_placement SET generation=generation+1,pending=1
        WHERE object=? AND (result IS NULL OR result='unknown')",
        [id],
    )?;
    Ok(())
}
