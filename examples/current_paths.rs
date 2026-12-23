//! Embedding example. Ask where the daily archives live. All data, including
//! the simulated registry, is ephemeral. A location never grants device access.
use oh_my_brain::cognition::*;
use serde_json::json;

fn main() -> Outcome<()> {
    let mut k = Kernel::open(":memory:")?;
    let mut host = Policy::reader("host", 1, 1, 200, []);
    host.objects = None;
    host.relations = None;
    host.fields = None;
    host.audit = true;
    host.evidence = true;
    host.wiki = true;
    host.write = true;
    k.install(&host)?;
    let mut guest = Policy::reader("assistant", 1, 1, 200, [1, 2, 3, 4, 5, 21, 22]);
    guest.relations = Some((10..=15).collect());
    k.install(&guest)?;

    let objects = [
        Fact::object(1, Class::Concept, "归档"),
        Fact::object(2, Class::Concept, "每日备份"),
        Fact::object(3, Class::Entity("project".into()), "简报"),
        Fact::object(4, Class::Entity("replica".into()), "副本甲"),
        Fact::object(5, Class::Entity("replica".into()), "副本乙"),
        Fact::object(21, Class::Entity("device".into()), "东京"),
        Fact::object(22, Class::Entity("device".into()), "东京"),
    ];
    let includes = Kind::Related("包括".into());
    let links = [
        Fact::link(10, 1, includes.clone(), 2),
        Fact::link(11, 3, Kind::ConceptOf, 2),
        Fact::link(12, 3, Kind::HasCopy, 4),
        Fact::link(13, 3, Kind::HasCopy, 5),
        Fact::link(14, 4, Kind::HostedOn, 21),
        Fact::link(15, 5, Kind::HostedOn, 22),
    ];
    let seed = Context {
        subject: "host",
        task: "seed",
        now: 10,
    };
    k.apply(
        &seed,
        &Batch {
            at: k.stamp(&seed)?,
            evidence: "fixture".into(),
            changes: objects
                .into_iter()
                .chain(links.iter().cloned())
                .map(Edit::Put)
                .collect(),
        },
    )?;
    let sample = |record, observed, until| Observation {
        record,
        source: "fixture-registry".into(),
        observed,
        until,
    };
    for f in &links {
        k.observe_versioned(&sample(Edit::Put(f.clone()), 11, 100), 11, 1)?;
    }
    let mut revision = None;
    for (task, now, want) in [
        ("start", 11, vec![21, 22]),
        ("dispute", 12, vec![22]),
        ("resolved", 13, vec![21, 22]),
        ("outdated", 15, vec![22]),
    ] {
        match now {
            12 => assert!(matches!(
                k.observe_versioned(&sample(Edit::Remove(Key::Link(14)), 12, 100), 12, 1),
                Err(Fault::Conflict)
            )),
            13 => {
                assert!(k.observe_versioned(&sample(Edit::Put(links[4].clone()), 13, 15), 13, 2)?)
            }
            _ => (),
        }
        let c = Context {
            subject: "assistant",
            task,
            now,
        };
        let stamp = k.begin_task(&c)?;
        assert_eq!(*revision.get_or_insert(stamp.revision), stamp.revision);
        let matching = k.query(
            &c,
            Query::ResolveName {
                term: "归档".into(),
                class: Class::Concept,
                after: None,
                limit: 2,
            },
        )?;
        let [one] = matching.nodes.as_slice() else {
            return Err(Fault::Conflict);
        };
        assert!(!matching.truncated);
        let root = matching.reference(one.id).ok_or(Fault::Stale)?;
        let steps = [
            (Direction::Outgoing, includes.clone()),
            (Direction::Incoming, Kind::ConceptOf),
            (Direction::Outgoing, Kind::HasCopy),
            (Direction::Outgoing, Kind::HostedOn),
        ]
        .into_iter()
        .map(|(direction, kind)| Hop {
            direction,
            kind: Some(kind),
        })
        .collect();
        let reply = k.query_current(
            &c,
            Query::Explore {
                walk: Walk {
                    root,
                    steps,
                    repeat: false,
                },
                budget: Budget {
                    scans: 16,
                    output: 16,
                },
            },
            LinkPolicy::RequireObserved,
        )?;
        assert!(!reply.answer.truncated);
        let devices = reply
            .answer
            .nodes
            .iter()
            .filter(|n| matches!(&n.class,Class::Entity(t) if t=="device"))
            .map(|n| n.id)
            .collect::<Vec<_>>();
        let admin = Context {
            subject: "host",
            ..c
        };
        k.end_task(&admin, TaskState::Completed)?;
        let review = k.review_link_gaps(&admin)?;
        assert_eq!(devices, want);
        assert_eq!(review.review.findings.len(), 2 - want.len());
        println!(
            "{}",
            json!({"task":task,"revision":stamp.revision,"devices":devices,"links":reply.evidence,"reviewed":review.review.findings.len()})
        );
    }
    Ok(())
}
