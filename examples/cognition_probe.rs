//! Synthetic baseline. Use release mode. Timings never gate correctness.
use ontobraid::cognition::*;
use serde_json::json;
use std::{hint::black_box, time::Instant};
const N: u32 = 10_000;

fn sample(mut f: impl FnMut(), iterations: usize) -> serde_json::Value {
    let mut us = Vec::with_capacity(iterations);
    for _ in 0..iterations {
        let now = Instant::now();
        f();
        us.push(now.elapsed().as_nanos() as f64 / 1000.);
    }
    let first = us[0];
    us.sort_by(f64::total_cmp);
    json!({"first_us":first,"p50_us":us[iterations/2],"p95_us":us[iterations*95/100],"runs":iterations})
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mode = std::env::args().nth(1).unwrap_or_default();
    let mapped = match mode.as_str() {
        "a" => false,
        "b" => true,
        _ => return Err("usage: cognition_probe a|b".into()),
    };
    let dir = tempfile::tempdir()?;
    let path = dir.path().join("probe.sqlite");
    {
        let mut db = Store::open(&path)?;
        let mut changes: Vec<_> = (0..=N).map(Change::AddNode).collect();
        for id in 1..=N {
            changes.push(Change::Connect {
                relation: id,
                source: id - 1,
                kind: 1,
                target: id,
            });
            changes.push(Change::Connect {
                relation: N + id,
                source: 0,
                kind: 2,
                target: id,
            });
        }
        db.apply(0, &changes)?;
        if mapped {
            db.checkpoint()?
        }
    }
    let open = || {
        if mapped {
            Store::open_mapped(&path)
        } else {
            Store::open(&path)
        }
    };
    let startup = sample(
        || {
            black_box(open().unwrap());
        },
        31,
    );
    let mut db = open()?;
    assert_eq!(db.graph().mapping_limit().is_some(), mapped);
    let chain = sample(
        || {
            let r = db
                .graph()
                .reachable(0, Direction::Outgoing, Some(1), N as usize)
                .unwrap()
                .unwrap();
            assert_eq!(r.nodes.len(), N as usize + 1);
            assert!(!r.truncated);
            black_box(r);
        },
        101,
    );
    let hub = sample(
        || {
            let r = db
                .graph()
                .reachable(0, Direction::Outgoing, Some(1), 1)
                .unwrap()
                .unwrap();
            assert_eq!(r.scanned, 1);
            black_box(r);
        },
        1001,
    );
    let reverse = sample(
        || {
            let r = db
                .graph()
                .reachable(N, Direction::Incoming, Some(1), 512)
                .unwrap()
                .unwrap();
            assert_eq!(r.scanned, 512);
            black_box(r);
        },
        201,
    );
    let mut next = 1;
    let update = sample(
        || {
            let revision = db.graph().revision();
            db.apply(
                revision,
                &[
                    Change::Disconnect(N),
                    Change::Connect {
                        relation: N,
                        source: N - 1,
                        kind: 1,
                        target: next,
                    },
                ],
            )
            .unwrap();
            next = if next == 1 { N } else { 1 };
        },
        101,
    );
    println!(
        "{}",
        json!({"mode":mode,"nodes":N+1,"edges":2*N,"open_close":startup,"chain":chain,
        "hub":hub,"reverse512":reverse,"update":update,"overlay":db.graph().overlay_rows()})
    );
    scoped(mapped)
}

fn scoped(mapped: bool) -> Result<(), Box<dyn std::error::Error>> {
    let dir = tempfile::tempdir()?;
    let path = dir.path().join("service.sqlite");
    let mut k = Kernel::open(&path)?;
    let ctx = Context {
        subject: "agent",
        task: "bench",
        now: 100,
    };
    k.install(&Policy {
        objects: None,
        relations: None,
        write: true,
        ..Policy::reader("agent", 1, 1, 200, [])
    })?;
    let mut changes: Vec<_> = (0..=N)
        .map(|n| {
            Edit::Put(Fact::object(
                n,
                Class::Entity("service".into()),
                n.to_string(),
            ))
        })
        .collect();
    for id in 1..=N {
        changes.push(Edit::Put(Fact::link(id, id - 1, Kind::Requires, id)));
        changes.push(Edit::Put(Fact::link(N + id, 0, Kind::Relay, id)));
    }
    let at = k.apply(
        &ctx,
        &Batch {
            at: k.stamp(&ctx)?,
            evidence: "synthetic".into(),
            changes,
        },
    )?;
    if mapped {
        k.checkpoint()?
    }
    let query = Request::Read(Query::Route {
        from: Reference {
            at: at.clone(),
            id: 0,
        },
        to: Reference { at, id: N },
        via: Hop {
            direction: Direction::Outgoing,
            kind: Some(Kind::Requires),
        },
        budget: Budget {
            scans: N as usize,
            output: 4,
        },
    });
    let line = serde_json::to_vec(&query)?;
    let mut size = 0;
    let timing = sample(
        || {
            let result = k.exchange(&ctx, &line);
            assert_eq!(result["answer"]["decision"]["connected"]["hops"], N);
            assert_eq!(result["answer"]["facts"].as_array().unwrap().len(), 4);
            size = serde_json::to_vec(&result).unwrap().len();
        },
        101,
    );
    println!(
        "{}",
        json!({"mapped":mapped,"scoped_route":timing,"bytes":size})
    );
    Ok(())
}
