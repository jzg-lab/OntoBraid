//! Measure end-to-end scoped read time. Other activity is interleaved but
//! excluded from the timer. File paths point into a private temporary directory.
use oh_my_brain::cognition::*;
use serde_json::json;
use std::path::PathBuf;
use std::time::{Duration, Instant};

fn link(id: Id) -> Fact {
    Fact::link(id, id, Kind::Requires, id + 1)
}
fn ctx(task: &str) -> Context<'_> {
    Context {
        subject: "lab",
        task,
        now: 20,
    }
}
fn observe(k: &mut Kernel, edit: Edit, seq: i64) -> Outcome<()> {
    let o = Observation {
        record: edit,
        source: "simulated".into(),
        observed: 15,
        until: 1000,
    };
    assert!(k.observe_versioned(&o, 20, seq)?);
    Ok(())
}
fn setup(path: &PathBuf, n: Id) -> Outcome<Kernel> {
    let mut k = Kernel::open(path)?;
    let mut policy = Policy::reader("lab", 1, 1, 1000, []);
    policy.objects = None;
    policy.relations = None;
    policy.write = true;
    k.install(&policy)?;
    let c = Context {
        now: 10,
        ..ctx("seed")
    };
    let objects =
        (1..=n + 3).map(|id| Fact::object(id, Class::Entity("item".into()), format!("item-{id}")));
    let links = (1..=n).chain([n + 2]).map(link);
    k.apply(
        &c,
        &Batch {
            at: k.stamp(&c)?,
            evidence: "chain".into(),
            changes: objects.chain(links).map(Edit::Put).collect(),
        },
    )?;
    for id in 1..=n {
        observe(&mut k, Edit::Put(link(id)), 1)?;
    }
    Ok(k)
}
fn query(k: &mut Kernel, c: &Context<'_>, q: Query, strict: bool) -> Outcome<Answer> {
    if !strict {
        return k.query(c, q);
    }
    let result = k.query_current(c, q, LinkPolicy::RequireObserved)?;
    assert_eq!(result.evidence.blocked, 0);
    assert_eq!(result.evidence.confirmed, result.answer.scanned);
    Ok(result.answer)
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let path = PathBuf::from(std::env::args_os().nth(1).expect("temporary path"));
    let n = std::env::args().nth(2).unwrap().parse::<Id>()?;
    assert!((128..=30000).contains(&n) && !path.exists() && !path.is_symlink());
    let mut k = setup(&path, n)?;
    let mut other = Kernel::open(&path)?;
    let c = ctx("walk");
    let writer = ctx("other");
    let at = k.stamp(&c)?;
    let reference = |id| Reference { at: at.clone(), id };
    let budget = Budget {
        scans: 64,
        output: 64,
    };
    let begin = || Query::Explore {
        walk: Walk {
            root: reference(1),
            steps: vec![Hop {
                direction: Direction::Outgoing,
                kind: Some(Kind::Requires),
            }],
            repeat: true,
        },
        budget,
    };
    let mut results = vec![];
    let mut seq = 1;
    for run in 0..5usize {
        let mut variants = [
            "route",
            "route-checked",
            "ordinary",
            "quiet",
            "lookup",
            "observation",
        ];
        variants.rotate_left(run);
        for mode in variants {
            let mut duration = Duration::ZERO;
            let mut calls = 0usize;
            if mode.starts_with("route") {
                let q = Query::DependencyRoute {
                    from: reference(1),
                    to: reference(n + 1),
                    reverse: false,
                    budget: Budget {
                        output: 2,
                        scans: n as usize,
                    },
                };
                let clock = Instant::now();
                let a = query(&mut k, &c, q, mode == "route-checked")?;
                duration += clock.elapsed();
                calls += 1;
                assert_eq!(
                    a.decision,
                    Some(Decision::Connected {
                        hops: n as usize,
                        omitted: n as usize - 2
                    })
                );
                assert!(!a.truncated && a.facts.len() == 2);
            } else {
                let mut next = begin();
                let mut expected = 1;
                loop {
                    let clock = Instant::now();
                    let a = query(&mut k, &c, next, mode != "ordinary")?;
                    duration += clock.elapsed();
                    calls += 1;
                    assert_eq!(a.facts.len(), a.scanned);
                    for d in a.facts {
                        assert_eq!(d.fact, link(expected));
                        expected += 1;
                    }
                    if !a.truncated {
                        break;
                    }
                    match mode {
                        "lookup" => {
                            other.query(
                                &writer,
                                Query::Details {
                                    object: reference(n + 3),
                                    wiki: false,
                                },
                            )?;
                        }
                        "observation" => {
                            seq += 1;
                            observe(&mut other, Edit::Put(link(n + 2)), seq)?;
                        }
                        _ => (),
                    }
                    next = Query::Resume {
                        cursor: a.cursor.unwrap(),
                        budget,
                    };
                }
                assert_eq!(expected, n + 1);
            }
            results
                .push(json!({"n":n,"mode":mode,"run":run,"ns":duration.as_nanos(),"calls":calls}));
        }
    }
    let first = query(&mut k, &c, begin(), true)?;
    observe(&mut other, Edit::Remove(Key::Link(32)), 2)?;
    assert!(matches!(
        k.query_current(
            &c,
            Query::Resume {
                cursor: first.cursor.unwrap(),
                budget
            },
            LinkPolicy::RequireObserved
        ),
        Err(Fault::Stale)
    ));
    assert_eq!(k.stamp(&c)?, at);
    println!("{}", json!({"rows":results,"stale":true}));
    Ok(())
}
