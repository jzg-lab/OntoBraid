//! Small synthetic graph runner. Only Python sees the expected closure.
use oh_my_brain::cognition::*;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{collections::BTreeSet, io};

#[derive(Deserialize)]
struct Workspace {
    n: Id,
    edges: Vec<(Id, Id, Id, String)>,
    nodes: BTreeSet<Id>,
    visible: BTreeSet<Id>,
    roots: Vec<Id>,
    page: usize,
}

fn load(data: &Workspace) -> Outcome<Kernel> {
    let mut k = Kernel::open(":memory:")?;
    let mut owner = Policy::reader("owner", 1, 1, 100, []);
    owner.objects = None;
    owner.relations = None;
    owner.write = true;
    k.install(&owner)?;
    let mut reader = Policy::reader("reader", 1, 1, 100, data.nodes.iter().copied());
    reader.relations = Some(data.visible.clone());
    k.install(&reader)?;
    let mut changes = (1..=data.n)
        .map(|i| {
            Edit::Put(Fact::object(
                i,
                Class::Entity("item".into()),
                format!("item-{i}"),
            ))
        })
        .collect::<Vec<_>>();
    let c = Context {
        subject: "owner",
        task: "build",
        now: 10,
    };
    let mut samples = vec![];
    for (id, u, v, status) in &data.edges {
        let link = Fact::Link {
            id: *id,
            source: *u,
            target: *v,
            kind: Kind::Requires,
            until: (status == "ended").then_some(20),
        };
        changes.push(Edit::Put(link.clone()));
        let mut obs = Observation {
            record: Edit::Put(link),
            source: "local".into(),
            observed: 11,
            until: 60,
        };
        match status.as_str() {
            "ok" | "ended" | "disputed" => (),
            "missing" => continue,
            "early" => obs.observed = 9,
            "expired" => obs.until = 20,
            "removed" => obs.record = Edit::Remove(Key::Link(*id)),
            "other" => obs.record = Edit::Put(Fact::link(*id, *v, Kind::Requires, *u)),
            _ => return Err(Fault::Invalid("edge class")),
        }
        samples.push((obs, status == "disputed"));
    }
    k.apply(
        &c,
        &Batch {
            at: k.stamp(&c)?,
            changes,
            evidence: "synth".into(),
        },
    )?;
    for (mut obs, disputed) in samples {
        assert!(k.observe_versioned(&obs, 11, 1)?);
        if disputed {
            obs.record = Edit::Remove(obs.record.key());
            assert!(matches!(
                k.observe_versioned(&obs, 11, 1),
                Err(Fault::Conflict)
            ));
        }
    }
    Ok(k)
}

fn run(data: Workspace) -> Outcome<Vec<Value>> {
    let mut k = load(&data)?;
    let c = Context {
        subject: "reader",
        task: "test",
        now: 20,
    };
    let at = k.stamp(&c)?;
    let reference = |id| Reference { at: at.clone(), id };
    let mut rows = vec![];
    for root in data.roots {
        for direction in [Direction::Outgoing, Direction::Incoming] {
            for policy in [LinkPolicy::WhenObserved, LinkPolicy::RequireObserved] {
                let step = Hop {
                    direction,
                    kind: Some(Kind::Requires),
                };
                let mut readings = vec![];
                for page in [data.page, 512] {
                    let budget = Budget {
                        scans: page,
                        output: page,
                    };
                    let mut q = Query::Explore {
                        walk: Walk {
                            root: reference(root),
                            steps: vec![step.clone()],
                            repeat: true,
                        },
                        budget,
                    };
                    let (mut scans, mut calls, mut blocked, mut registered) = (0, 0, 0, 0);
                    let (mut edges, mut nodes, mut gaps) =
                        (BTreeSet::new(), BTreeSet::new(), BTreeSet::new());
                    let mut partial = false;
                    loop {
                        let r = k.query_current(&c, q, policy)?;
                        let e = r.evidence;
                        let a = r.answer;
                        assert!(a.scanned <= page && a.facts.len() <= page);
                        assert_eq!(a.scanned, e.confirmed + e.blocked + e.registered);
                        assert_eq!(e.gaps.len(), e.blocked.min(8));
                        assert_eq!(e.partial, e.blocked > 8);
                        partial |= e.partial;
                        scans += a.scanned;
                        calls += 1;
                        blocked += e.blocked;
                        registered += e.registered;
                        for gap in e.gaps {
                            assert!(gaps.insert(gap.relation));
                        }
                        for doc in a.facts {
                            assert!(doc.evidence.is_none());
                            let Key::Link(id) = doc.fact.key() else {
                                panic!("only links")
                            };
                            assert!(edges.insert(id));
                        }
                        for card in a.nodes {
                            assert!(nodes.insert(card.id));
                        }
                        if !a.truncated {
                            break;
                        }
                        assert!(calls <= data.edges.len());
                        q = Query::Resume {
                            cursor: a.cursor.unwrap(),
                            budget,
                        };
                    }
                    readings.push(json!({"calls":calls,"scans":scans,"blocked":blocked,"registered":registered,"edges":edges,"nodes":nodes,"gaps":gaps,"partial":partial}));
                }
                let mut routes = vec![];
                for &dest in &data.nodes {
                    if dest == root {
                        continue;
                    }
                    let r = k.query_current(
                        &c,
                        Query::Route {
                            from: reference(root),
                            to: reference(dest),
                            via: step.clone(),
                            budget: Budget {
                                scans: 100000,
                                output: 512,
                            },
                        },
                        policy,
                    )?;
                    assert!(!r.answer.truncated);
                    let hops = match r.answer.decision {
                        Some(Decision::Connected { hops, omitted: 0 }) => hops as i64,
                        Some(Decision::Unknown) => -1,
                        Some(Decision::NoPathInScope) => -2,
                        _ => return Err(Fault::Conflict),
                    };
                    let route = r
                        .answer
                        .facts
                        .iter()
                        .map(|doc| match doc.fact.key() {
                            Key::Link(id) => id,
                            _ => panic!("route"),
                        })
                        .collect::<Vec<_>>();
                    routes.push((dest, hops, route));
                }
                rows.push(json!({"root":root,"direction":direction,"policy":policy,"readings":readings,"routes":routes}));
            }
        }
    }
    Ok(rows)
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let data = serde_json::from_reader(io::stdin().lock())?;
    serde_json::to_writer(io::stdout().lock(), &run(data)?)?;
    Ok(())
}
