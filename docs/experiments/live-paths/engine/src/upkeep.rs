//! Only enabled with --upkeep or --batches. An isolated host explicitly approves a pinned
//! source delta. The public current-link read path never modifies registration.
use super::{Input, explore, init};
use oh_my_brain::cognition::*;
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};

fn admin(task: &str) -> Context<'_> {
    Context {
        subject: "curator",
        task,
        now: 12,
    }
}
fn retire(
    k: &mut Kernel,
    task: &str,
    keys: &BTreeSet<Key>,
    allowed: &BTreeSet<Key>,
) -> Outcome<()> {
    if keys.is_empty() {
        return Ok(());
    }
    assert!(keys.is_subset(allowed));
    let c = admin(task);
    let at = k.begin_task(&c)?;
    let batch = Batch {
        at,
        changes: keys.iter().cloned().map(Edit::Remove).collect(),
        evidence: "trusted-order".into(),
    };
    let preview = k.preview(&c, &batch)?;
    assert_eq!(preview.changes.len(), keys.len());
    for x in &preview.changes {
        assert!(x.after.is_none() && keys.contains(&x.before.as_ref().unwrap().fact.key()));
    }
    // This fixture allows exactly the proven superseded keys. The kernel
    // distinguishes ordinary related links from operational relationships.
    if preview.needs_confirmation {
        k.confirm(&c, &batch)?;
    } else {
        k.apply(&c, &batch)?;
    }
    k.end_task(&c, TaskState::Completed)?;
    let log = k.journal(&c)?;
    assert_eq!(log.operations.len(), keys.len());
    assert_eq!(log.actions.len(), 1);
    assert!(matches!(
        log.actions[0].event,
        Event::Commit {confirmed, ..} if confirmed==preview.needs_confirmation
    ));
    for op in log.operations {
        assert!(op.delta.after.is_none());
        let d = op.delta.before.unwrap();
        assert_eq!(d.revision, 1);
        assert!(keys.contains(&d.fact.key()));
    }
    Ok(())
}

pub(super) fn study(data: &Input, batches: bool) -> Outcome<Value> {
    let mut newest = BTreeMap::new();
    for &[id, a, p, _] in &data.edges {
        let v = newest.entry((a, p)).or_insert(id);
        *v = (*v).max(id);
    }
    let retired = data
        .edges
        .iter()
        .filter(|[id, a, p, _]| newest[&(*a, *p)] != *id)
        .map(|&[id, _, _, _]| Key::Link(id))
        .collect::<BTreeSet<_>>();
    let mut results = Vec::new();
    let strategies: &[(&str, usize)] = if batches {
        &[
            ("batch4", 4),
            ("batch8", 8),
            ("batch16", 16),
            ("batch32", 32),
            ("batch100", 100),
        ]
    } else {
        &[("retain", 0), ("local", 1), ("source", 0)]
    };
    for &(mode, interval) in strategies {
        let mut k = init(data)?;
        let mut policy = Policy::reader("curator", 1, 1, 900, []);
        policy.objects = None;
        policy.fields = None;
        policy.relations = None;
        policy.confirm = true;
        policy.evidence = true;
        policy.audit = true;
        policy.wiki = true;
        policy.write = true;
        k.install(&policy)?;
        let mut changed = BTreeSet::new();
        let initial = if mode == "source" {
            retire(&mut k, "initial", &retired, &retired)?;
            changed = retired.clone();
            changed.len()
        } else {
            0
        };
        let mut rows = vec![];
        for pass in 0..2 {
            let mut pending = BTreeSet::new();
            for j in 0..data.roots.len() {
                let i = if pass == 0 {
                    j
                } else {
                    data.roots.len() - 1 - j
                };
                let task = format!("lookup-{pass}-{i}");
                let c = Context {
                    subject: "reader",
                    ..admin(&task)
                };
                k.begin_task(&c)?;
                let a = explore(
                    &mut k,
                    &c,
                    data.roots[i],
                    Some(LinkPolicy::RequireObserved),
                    false,
                )?;
                let c = admin(&task);
                k.end_task(&c, TaskState::Completed)?;
                let log = k.journal(&c)?;
                assert!(log.operations.is_empty());
                assert_eq!(log.actions.len(), a.calls * 2);
                let gaps = k.review_link_gaps(&c)?;
                let keys = gaps
                    .review
                    .findings
                    .into_iter()
                    .map(|f| {
                        let Verdict::Correction(Edit::Remove(key)) = f.verdict else {
                            panic!("unverified update")
                        };
                        assert_eq!(key, f.key);
                        key
                    })
                    .collect::<BTreeSet<_>>();
                assert!(keys.is_subset(&retired) && keys.is_disjoint(&changed));
                if interval > 0 {
                    pending.extend(keys.iter().cloned());
                }
                let edits = if !pending.is_empty()
                    && ((j + 1) % interval == 0 || j + 1 == data.roots.len())
                {
                    retire(&mut k, &format!("edit-{pass}-{i}"), &pending, &retired)?;
                    assert!(pending.is_disjoint(&changed));
                    let size = pending.len();
                    changed.append(&mut pending);
                    size
                } else {
                    0
                };
                rows.push(json!({"n":i,"pass":pass,"paths":a.paths,"scans":a.scans,"blocked":a.blocked,
                                 "calls":a.calls,"sample":keys.len(),"partial":gaps.partial,"edits":edits}));
            }
            assert!(pending.is_empty());
        }
        let history = k.journal(&admin("seed"))?;
        assert_eq!(
            history.operations.len(),
            data.nodes as usize + data.edges.len()
        );
        let originals = history
            .operations
            .into_iter()
            .map(|op| op.delta.after.unwrap().fact.key())
            .collect::<BTreeSet<_>>();
        assert!(retired.is_subset(&originals));
        results.push(
            json!({"mode":mode,"initial":initial,"superseded":retired.len(),"changed":changed.len(),
                            "original":originals.len(),"rows":rows}),
        );
    }
    Ok(json!(results))
}
