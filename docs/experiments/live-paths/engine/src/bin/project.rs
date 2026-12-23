//! Walk both directions of two lockfile projections during a simulated switch.
use oh_my_brain::cognition::*;
use serde::Deserialize;
use serde_json::{Value, json};
use std::{collections::BTreeSet, io};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ChangeSet {
    nodes: Id,
    common: Vec<[Id; 3]>,
    added: Vec<[Id; 3]>,
}
fn links(rows: Vec<[Id; 3]>) -> Vec<Edit> {
    rows.into_iter()
        .map(|[id, source, target]| Edit::Put(Fact::link(id, source, Kind::Requires, target)))
        .collect()
}
fn stage(k: &mut Kernel, changes: Vec<Edit>, now: i64) -> Outcome<()> {
    let c = Context {
        subject: "host",
        task: "catalog",
        now,
    };
    let b = Batch {
        at: k.stamp(&c)?,
        evidence: "pinned-lock".into(),
        changes,
    };
    if k.preview(&c, &b)?.needs_confirmation {
        k.confirm(&c, &b)?;
    } else {
        k.apply(&c, &b)?;
    }
    Ok(())
}
fn update(k: &mut Kernel, edits: &[Edit], now: i64) -> Outcome<()> {
    for record in edits {
        assert!(k.observe_versioned(
            &Observation {
                record: record.clone(),
                source: "checkout".into(),
                observed: now,
                until: 100
            },
            now,
            now
        )?);
    }
    Ok(())
}
fn sample(k: &mut Kernel, n: Id, now: i64, task: &str) -> Outcome<Value> {
    let reader = Context {
        subject: "agent",
        task,
        now,
    };
    let stamp = k.begin_task(&reader)?;
    let mut rows = vec![];
    for (mode, policy) in [
        ("registered", None),
        ("checked", Some(LinkPolicy::WhenObserved)),
        ("strict", Some(LinkPolicy::RequireObserved)),
    ] {
        for root in 1..=n {
            for direction in [Direction::Outgoing, Direction::Incoming] {
                let budget = Budget {
                    scans: 37,
                    output: 15,
                };
                let mut request = Query::Explore {
                    walk: Walk {
                        root: Reference {
                            at: stamp.clone(),
                            id: root,
                        },
                        steps: vec![Hop {
                            direction,
                            kind: Some(Kind::Requires),
                        }],
                        repeat: true,
                    },
                    budget,
                };
                let (mut calls, mut scans, mut blocked) = (0, 0, 0);
                let mut edges = vec![];
                let mut nodes = BTreeSet::new();
                loop {
                    let r = if let Some(p) = policy {
                        let outcome = k.query_current(&reader, request, p)?;
                        blocked += outcome.evidence.blocked;
                        outcome.answer
                    } else {
                        k.query(&reader, request)?
                    };
                    assert_eq!(r.at, stamp);
                    calls += 1;
                    scans += r.scanned;
                    nodes.extend(r.nodes.into_iter().map(|x| x.id));
                    for doc in r.facts {
                        let Fact::Link { id, .. } = doc.fact else {
                            panic!("expected dependency")
                        };
                        edges.push(id);
                    }
                    if !r.truncated {
                        break;
                    }
                    request = Query::Resume {
                        cursor: r.cursor.unwrap(),
                        budget,
                    };
                }
                rows.push(json!({"mode":mode,"root":root,"direction":direction,"edges":edges,"nodes":nodes,"calls":calls,"scans":scans,"blocked":blocked}));
            }
        }
    }
    let admin = Context {
        subject: "host",
        task,
        now,
    };
    k.end_task(&admin, TaskState::Completed)?;
    let gaps = k.review_link_gaps(&admin)?;
    assert!(k.review(&admin)?.findings.is_empty());
    let keys = gaps
        .review
        .findings
        .into_iter()
        .map(|f| f.key)
        .collect::<Vec<_>>();
    Ok(
        json!({"task":task,"revision":stamp.revision,"rows":rows,"pending":keys,"partial":gaps.partial}),
    )
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let data: ChangeSet = serde_json::from_reader(io::stdin().lock())?;
    let mut k = Kernel::open(":memory:")?;
    for name in ["agent", "host"] {
        let mut p = Policy::reader(name, 1, 1, 200, []);
        p.objects = None;
        p.relations = None;
        if name == "host" {
            p.write = true;
            p.confirm = true;
            p.wiki = true;
            p.audit = true;
            p.evidence = true;
            p.fields = None;
        }
        k.install(&p)?;
    }
    let n = data.nodes;
    let common = links(data.common);
    let added = links(data.added);
    let remove = added
        .iter()
        .map(|e| Edit::Remove(e.key()))
        .collect::<Vec<_>>();
    let mut setup = (1..=n)
        .map(|id| {
            Edit::Put(Fact::object(
                id,
                Class::Entity("package".into()),
                format!("version-{id}"),
            ))
        })
        .collect::<Vec<_>>();
    setup.extend(common.iter().cloned());
    stage(&mut k, setup, 10)?;
    let mut phases = vec![sample(&mut k, n, 10, "old-unchecked")?];
    update(&mut k, &common, 11)?;
    phases.push(sample(&mut k, n, 11, "old")?);
    update(&mut k, &added, 12)?;
    phases.push(sample(&mut k, n, 12, "upgrade-seen")?);
    stage(&mut k, added.clone(), 13)?;
    update(&mut k, &added, 14)?;
    phases.push(sample(&mut k, n, 14, "upgrade")?);
    update(&mut k, &remove, 15)?;
    phases.push(sample(&mut k, n, 15, "rollback-seen")?);
    stage(&mut k, remove, 16)?;
    phases.push(sample(&mut k, n, 16, "rollback")?);
    stage(&mut k, added.clone(), 17)?;
    phases.push(sample(&mut k, n, 17, "restored-unchecked")?);
    update(&mut k, &added, 18)?;
    phases.push(sample(&mut k, n, 18, "restored")?);
    serde_json::to_writer(io::stdout().lock(), &phases)?;
    Ok(())
}
