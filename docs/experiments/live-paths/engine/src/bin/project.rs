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
// Only the trusted host calls this function. The caller has already checked
// both source digests and computed their exact difference. Hold the read
// surface closed during the switch. No live execution takes place here.
fn reconcile_delta(k: &mut Kernel, task: &str, changes: &[Edit], now: i64) -> Outcome<Value> {
    let c = Context {
        subject: "host",
        task,
        now,
    };
    let prior = k.begin_task(&c)?;
    let keys = changes.iter().map(Edit::key).collect::<BTreeSet<_>>();
    assert_eq!(keys.len(), changes.len());
    let batch = Batch {
        at: prior.clone(),
        evidence: format!("pinned-{task}"),
        changes: changes.to_vec(),
    };
    let preview = k.preview(&c, &batch)?;
    assert_eq!(preview.changes.len(), keys.len());
    let mut withdrawn = 0;
    for (delta, request) in preview.changes.iter().zip(changes) {
        match (&delta.before, &delta.after, request) {
            (None, Some(doc), Edit::Put(f)) if *f == doc.fact => (),
            (Some(doc), None, Edit::Remove(key)) if doc.fact.key() == *key => withdrawn += 1,
            _ => return Err(Fault::Conflict),
        }
    }
    assert_eq!(preview.needs_confirmation, withdrawn > 0);
    // The local fixture explicitly allows just this rollback.
    if withdrawn > 0 {
        assert_eq!(task, "sync-rollback");
        k.confirm(&c, &batch)?;
    } else {
        k.apply(&c, &batch)?;
    }
    update(k, changes, now + 1)?;
    k.trace_tool(
        &Context { now: now + 1, ..c },
        "checkout_delta",
        json!({"entries":keys.len(),"withdrawn":withdrawn}),
    )?;
    let admin = Context {
        subject: "reviewer",
        task,
        now: now + 1,
    };
    k.end_task(&admin, TaskState::Completed)?;
    let report = k.review_current(&admin, &keys)?;
    assert!(report.corrected.is_empty());
    assert_eq!(report.review.at.revision, prior.revision + 1);
    assert_eq!(report.review.findings.len(), keys.len());
    assert!(
        report
            .review
            .findings
            .iter()
            .all(|f| keys.contains(&f.key) && f.verdict == Verdict::Consistent)
    );
    let journal = k.journal(&admin)?;
    assert_eq!(journal.operations.len(), keys.len());
    assert_eq!(journal.actions.len(), 2);
    assert!(
        matches!(&journal.actions[0].event,Event::Commit{keys:actual,..} if actual.iter().cloned().collect::<BTreeSet<_>>()==keys)
    );
    assert!(matches!(&journal.actions[1].event,Event::Tool{name,..} if name=="checkout_delta"));
    Ok(
        json!({"keys":keys.len(),"withdrawn":withdrawn,"operations":journal.operations.len(),"actions":journal.actions.len(),"consistent":report.review.findings.len()}),
    )
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let data: ChangeSet = serde_json::from_reader(io::stdin().lock())?;
    let dest = std::env::args_os().nth(1).map(std::path::PathBuf::from);
    if let Some(path) = &dest {
        assert!(!path.is_symlink() && !path.exists());
    }
    let mut k = Kernel::open(dest.as_deref().unwrap_or(std::path::Path::new(":memory:")))?;
    for name in ["agent", "host", "reviewer"] {
        let mut p = Policy::reader(name, 1, 1, 200, []);
        p.objects = None;
        p.relations = None;
        if name != "agent" {
            p.write = name == "host";
            p.confirm = name == "host";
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
    if let Some(path) = dest {
        let mut phases = vec![];
        for (now, task, delta) in [
            (10, "old", &setup),
            (12, "upgrade", &added),
            (14, "rollback", &remove),
            (16, "restored", &added),
        ] {
            let log = reconcile_delta(&mut k, &format!("sync-{task}"), delta, now)?;
            drop(k);
            k = Kernel::open(&path)?;
            let mut r = sample(&mut k, n, now + 1, task)?;
            r["sync"] = log;
            phases.push(r);
        }
        serde_json::to_writer(io::stdout().lock(), &phases)?;
        return Ok(());
    }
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
