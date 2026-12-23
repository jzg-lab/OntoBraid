//! Isolated lifecycle exercise. Only the temporary SQLite file is affected.
//! The host supplies the schedule, registration and permission to change one link.
use oh_my_brain::cognition::*;
use serde_json::json;
use std::path::PathBuf;

fn owner(k: &mut Kernel, ctx: &Context<'_>, id: Id) -> Outcome<Answer> {
    let object = Reference {
        at: k.stamp(ctx)?,
        id,
    };
    k.query(ctx, Query::Owner { object })
}

fn endpoints(k: &mut Kernel, ctx: &Context<'_>) -> Outcome<Vec<Id>> {
    let root = Reference {
        at: k.stamp(ctx)?,
        id: 1,
    };
    let mut steps = vec![];
    for (direction, kind) in [
        (Direction::Outgoing, Kind::HasCopy),
        (Direction::Outgoing, Kind::HostedOn),
        (Direction::Incoming, Kind::Owner),
        (Direction::Outgoing, Kind::Requires),
    ] {
        steps.push(Hop {
            direction,
            kind: Some(kind),
        });
    }
    let answer = k.query(
        ctx,
        Query::Explore {
            walk: Walk {
                root,
                steps,
                repeat: false,
            },
            budget: Budget {
                output: 16,
                scans: 32,
            },
        },
    )?;
    assert!(!answer.truncated);
    let mut ids = answer.nodes.iter().map(|n| n.id).collect::<Vec<_>>();
    ids.sort_unstable();
    Ok(ids)
}

fn main() -> Outcome<()> {
    let path = PathBuf::from(std::env::args_os().nth(1).expect("private empty file"));
    assert!(path.is_file() && !path.is_symlink() && path.metadata().unwrap().len() == 0);
    let mut k = Kernel::open(&path)?;
    for who in ["curator", "front", "fresh"] {
        let mut p = Policy::reader(who, 1, 1, 200, []);
        p.objects = None;
        p.relations = None;
        p.fields = None;
        p.audit = who == "curator";
        p.wiki = p.audit;
        p.evidence = p.audit;
        p.write = who != "fresh";
        if who == "front" {
            p.editable = Some([Key::Link(70)].into());
        }
        k.install(&p)?;
    }
    let setup = Context {
        subject: "curator",
        task: "seed",
        now: 99,
    };
    let entity = |id, kind: &str, name: &str| Fact::object(id, Class::Entity(kind.into()), name);
    let facts = vec![
        entity(1, "project", "news"),
        entity(2, "replica", "daily"),
        entity(21, "device", "east"),
        entity(22, "device", "east"),
        Fact::object(3, Class::Group, "operations"),
        Fact::object(4, Class::Group, "global"),
        entity(5, "person", "individual"),
        entity(6, "record", "brief"),
        Fact::link(10, 1, Kind::HasCopy, 2),
        Fact::link(11, 2, Kind::HostedOn, 21),
        Fact::link(12, 4, Kind::Member, 21),
        Fact::link(13, 4, Kind::Member, 22),
        Fact::link(14, 3, Kind::DefaultOwner, 4),
        Fact::link(15, 5, Kind::Requires, 6),
    ];
    k.apply(
        &setup,
        &Batch {
            at: k.stamp(&setup)?,
            evidence: "fixture".into(),
            changes: facts.into_iter().map(Edit::Put).collect(),
        },
    )?;
    let front = Context {
        subject: "front",
        task: "handoff",
        now: 100,
    };
    let admin = Context {
        subject: "curator",
        ..front.clone()
    };
    k.begin_task(&front)?;
    let matches = k.query(
        &front,
        Query::ResolveName {
            class: Class::Entity("device".into()),
            term: "east".into(),
            after: None,
            limit: 8,
        },
    )?;
    assert_eq!(matches.nodes.len(), 2);
    let path_ids = endpoints(&mut k, &front)?;
    let choices: Vec<_> = matches
        .nodes
        .iter()
        .filter(|n| path_ids.contains(&n.id))
        .map(|n| n.id)
        .collect();
    let [target] = choices.as_slice() else {
        return Err(Fault::Conflict);
    };
    assert_eq!(*target, 21);
    assert_eq!(
        owner(&mut k, &front, *target)?.decision,
        Some(Decision::Owner(3))
    );
    let until = 110;
    let assignment = Fact::Link {
        id: 70,
        source: 5,
        kind: Kind::Owner,
        target: *target,
        until: Some(until),
    };
    k.reserve_link(&front, &assignment)?;
    let edit = Edit::Put(assignment);
    k.apply(
        &front,
        &Batch {
            at: k.stamp(&front)?,
            changes: vec![edit.clone()],
            evidence: "temporary".into(),
        },
    )?;
    k.trace_tool(&front, "assignment", json!({"link":70,"until":until}))?;
    k.end_task(&admin, TaskState::Completed)?;
    let relevant = k.latest_operations(&admin, 1)?;
    let keys: std::collections::BTreeSet<Key> = relevant
        .iter()
        .map(|op| op.delta.after.as_ref().unwrap().fact.key())
        .collect();
    assert_eq!(keys, [Key::Link(70)].into());
    let mut checks = vec![];
    let mut check = |k: &mut Kernel, now, expected| -> Outcome<()> {
        let r = k.review_current(
            &Context {
                now,
                ..admin.clone()
            },
            &keys,
        )?;
        assert!(r.corrected.is_empty());
        assert_eq!(r.review.findings.len(), 1);
        assert_eq!(r.review.findings[0].verdict, expected);
        checks.push(expected);
        Ok(())
    };
    check(&mut k, 100, Verdict::MissingEvidence)?;
    let good = Observation {
        record: edit,
        source: "registry".into(),
        observed: 101,
        until,
    };
    assert!(k.observe_versioned(&good, 101, 2)?);
    check(&mut k, 101, Verdict::Consistent)?;
    let opposite = Observation {
        record: Edit::Remove(Key::Link(70)),
        ..good.clone()
    };
    assert!(!k.observe_versioned(&opposite, 102, 1)?);
    assert!(matches!(
        k.observe_versioned(&opposite, 102, 2),
        Err(Fault::Conflict)
    ));
    check(&mut k, 102, Verdict::Disputed)?;
    // A review verdict and an owner's graph edge are distinct kinds of evidence.
    // Inspect both without deciding whether to allow any downstream operation.
    let audit_reader = Context {
        subject: "fresh",
        task: "observe",
        now: 102,
    };
    k.begin_task(&audit_reader)?;
    let snapshot = owner(&mut k, &audit_reader, *target)?;
    let disputed_owner_visible = matches!(snapshot.decision, Some(Decision::Owner(5)));
    k.end_task(
        &Context {
            subject: "curator",
            ..audit_reader
        },
        TaskState::Completed,
    )?;
    let update = Observation {
        observed: 103,
        ..good.clone()
    };
    assert!(k.observe_versioned(&update, 103, 3)?);
    check(&mut k, 103, Verdict::Consistent)?;
    drop(k);
    let mut k = Kernel::open(&path)?;
    let fresh = Context {
        subject: "fresh",
        task: "next",
        now: 109,
    };
    k.begin_task(&fresh)?;
    let during = owner(&mut k, &fresh, *target)?;
    assert_eq!(during.decision, Some(Decision::Owner(5)));
    assert_eq!(during.until, until);
    assert_eq!(
        owner(&mut k, &fresh, 22)?.decision,
        Some(Decision::Owner(3))
    );
    let active = endpoints(&mut k, &fresh)?;
    assert_eq!(active, [1, 2, 5, 6, 21]);
    let after = Context {
        now: until,
        ..fresh
    };
    let expired = endpoints(&mut k, &after)?;
    assert_eq!(expired, [1, 2, 21]);
    let fallback = owner(&mut k, &after, *target)?;
    assert_eq!(fallback.decision, Some(Decision::Owner(3)));
    assert_eq!(during.at.revision, fallback.at.revision);
    assert_eq!(snapshot.at.revision, during.at.revision);
    assert_eq!(
        owner(&mut k, &after, 22)?.decision,
        Some(Decision::Owner(3))
    );
    k.end_task(
        &Context {
            subject: "curator",
            ..after.clone()
        },
        TaskState::Completed,
    )?;
    check(&mut k, until, Verdict::Expired)?;
    let log = k.journal(&Context {
        now: until,
        ..admin
    })?;
    assert_eq!(log.operations.len(), 1);
    let revision = log.operations[0].revision;
    assert!(log.actions.iter().any(|a| a.revision == revision
        && matches!(&a.event,Event::Commit{keys,..} if *keys==vec![Key::Link(70)])));
    assert!(log.actions.iter().any(|a| a.revision==revision && matches!(&a.event,Event::Tool{name,result} if name=="assignment" && result["link"]==70)));
    assert_eq!(
        log.operations[0].delta.after.as_ref().unwrap().fact,
        match good.record {
            Edit::Put(f) => f,
            _ => unreachable!(),
        }
    );
    println!(
        "{}",
        json!({"disputed_owner_visible":disputed_owner_visible,"name_matches":matches.nodes.len(),"checks":checks,"operations":log.operations.len(),"actions":log.actions.len(),"active_nodes":active.len(),"expired_nodes":expired.len(),"same_revision":true,"retained":true,"fresh_reader":true})
    );
    Ok(())
}
