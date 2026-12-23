//! The fixture knows the source state. The query side sees only the graph and,
//! for one condition, the host's current project selection. No resource I/O.
use oh_my_brain::cognition::*;
use serde_json::{Value, json};
use std::collections::BTreeMap;

fn setup(cue: u32, states: [u32; 3]) -> Outcome<Kernel> {
    let mut k = Kernel::open(":memory:")?;
    let mut host = Policy::reader("fixture", 1, 1, 100, []);
    host.objects = None;
    host.relations = None;
    host.write = true;
    host.audit = true;
    host.evidence = true;
    host.wiki = true;
    host.fields = None;
    k.install(&host)?;
    let mut guest = Policy::reader("reader", 1, 1, 100, [1, 2, 3, 7, 8, 11, 12, 13, 21, 22, 23]);
    guest.relations = Some((101..=110).collect());
    k.install(&guest)?;
    let entity = |class: &str| Class::Entity(class.into());
    let objects = [
        Fact::object(1, Class::Concept, "归档"),
        Fact::object(2, Class::Concept, "每日备份"),
        Fact::object(3, Class::Concept, "测试快照"),
        Fact::object(7, entity("project"), "简报"),
        Fact::object(8, entity("project"), "简报"),
        Fact::object(11, entity("replica"), "甲1"),
        Fact::object(12, entity("replica"), "甲2"),
        Fact::object(13, entity("replica"), "乙1"),
        Fact::object(21, entity("device"), "东京"),
        Fact::object(22, entity("device"), "东京"),
        Fact::object(23, entity("device"), "东京"),
    ];
    // Status codes 0..3 mean corroborated, absent, expired and withdrawn.
    let mut edges = vec![
        (103, 7, Kind::ConceptOf, 2, states[0]),
        (104, 7, Kind::HasCopy, 11, states[1]),
        (105, 11, Kind::HostedOn, 21, states[2]),
        (106, 7, Kind::HasCopy, 12, 0),
        (107, 12, Kind::HostedOn, 22, 0),
        (108, 8, Kind::ConceptOf, 3, 0),
        (109, 8, Kind::HasCopy, 13, 0),
        (110, 13, Kind::HostedOn, 23, 0),
    ];
    if cue != 2 {
        edges.push((101, 1, Kind::Related("包括".into()), 2, u32::from(cue != 0)));
    }
    if cue >= 2 {
        edges.push((102, 1, Kind::Related("包括".into()), 3, 1));
    }
    let ctx = Context {
        subject: "fixture",
        task: "seed",
        now: 10,
    };
    let mut changes = objects.into_iter().map(Edit::Put).collect::<Vec<_>>();
    let mut evidence = vec![];
    for (id, a, kind, b, status) in edges {
        let record = Edit::Put(Fact::link(id, a, kind, b));
        changes.push(record.clone());
        if status != 1 {
            evidence.push(Observation {
                record: if status == 3 {
                    Edit::Remove(Key::Link(id))
                } else {
                    record
                },
                source: "source".into(),
                observed: 11,
                until: if status == 2 { 12 } else { 100 },
            });
        }
    }
    k.apply(
        &ctx,
        &Batch {
            at: k.stamp(&ctx)?,
            changes,
            evidence: "synthetic".into(),
        },
    )?;
    for record in evidence {
        assert!(k.observe_versioned(&record, 11, 1)?);
    }
    Ok(k)
}

fn search(
    k: &mut Kernel,
    task: &str,
    policy: [LinkPolicy; 4],
    selected: Option<Id>,
    named: bool,
) -> Outcome<Value> {
    let c = Context {
        subject: "reader",
        task,
        now: 12,
    };
    k.begin_task(&c)?;
    let start = k.query(
        &c,
        Query::ResolveName {
            term: if named { "每日备份" } else { "归档" }.into(),
            class: Class::Concept,
            after: None,
            limit: 2,
        },
    )?;
    if start.truncated || start.nodes.len() != 1 || (named && start.nodes[0].id != 2) {
        return Err(Fault::Conflict);
    }
    let mut frontier = vec![start.reference(start.nodes[0].id).ok_or(Fault::Stale)?];
    let mut stats = vec![];
    let mut calls = 0;
    for (step, ((direction, kind), policy)) in [
        (Direction::Outgoing, Kind::Related("包括".into())),
        (Direction::Incoming, Kind::ConceptOf),
        (Direction::Outgoing, Kind::HasCopy),
        (Direction::Outgoing, Kind::HostedOn),
    ]
    .into_iter()
    .zip(policy)
    .enumerate()
    .skip(usize::from(named))
    {
        let mut next = BTreeMap::new();
        let (mut verified, mut registered, mut blocked) = (0, 0, 0);
        for root in frontier {
            let from = root.id;
            let response = k.query_current(
                &c,
                Query::Explore {
                    walk: Walk {
                        root,
                        steps: vec![Hop {
                            direction,
                            kind: Some(kind.clone()),
                        }],
                        repeat: false,
                    },
                    budget: Budget {
                        scans: 16,
                        output: 16,
                    },
                },
                policy,
            )?;
            calls += 1;
            let a = response.answer;
            let e = response.evidence;
            assert!(!a.truncated && !e.partial);
            assert_eq!(a.facts.len(), e.confirmed + e.registered);
            verified += e.confirmed;
            registered += e.registered;
            blocked += e.blocked;
            for n in &a.nodes {
                if n.id == from || (step == 1 && selected.is_some_and(|id| id != n.id)) {
                    continue;
                }
                next.insert(n.id, a.reference(n.id).ok_or(Fault::Stale)?);
            }
        }
        frontier = next.into_values().collect();
        stats.push([verified, registered, blocked]);
    }
    let devices = frontier.into_iter().map(|x| x.id).collect::<Vec<_>>();
    let admin = Context {
        subject: "fixture",
        ..c
    };
    k.end_task(&admin, TaskState::Completed)?;
    let log = k.journal(&admin)?;
    assert!(log.operations.is_empty());
    assert_eq!(log.actions.len(), 1 + calls * 2);
    Ok(json!({"devices":devices,"steps":stats,"calls":calls}))
}

fn main() -> Outcome<()> {
    use LinkPolicy::{RequireObserved as strict, WhenObserved as cue};
    let named = match std::env::args().nth(1).as_deref() {
        None => false,
        Some("--named") => true,
        _ => return Err(Fault::Invalid("mode")),
    };
    let modes: &[(&str, [LinkPolicy; 4], Option<Id>)] = if named {
        &[
            ("selected", [strict; 4], Some(7)),
            ("unrelated", [strict; 4], Some(8)),
        ]
    } else {
        &[
            ("strict", [strict; 4], None),
            ("registered", [cue; 4], None),
            ("split", [cue, strict, strict, strict], None),
            ("bound", [cue, strict, strict, strict], Some(7)),
        ]
    };
    let mut results = vec![];
    for id in 0..256 {
        let states = [(id / 16) % 4, (id / 4) % 4, id % 4];
        let mut k = setup(id / 64, states)?;
        let mut out = BTreeMap::new();
        for &(name, policy, selected) in modes {
            out.insert(name, search(&mut k, name, policy, selected, named)?);
        }
        results.push(json!({"key":id.to_string(),"cue":id/64,"states":states,"out":out}));
    }
    println!("{}", json!(results));
    Ok(())
}
