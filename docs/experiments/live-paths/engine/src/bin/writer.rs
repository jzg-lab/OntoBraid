//! Also compiled with the pre-integration kernel to exercise old writers.
use oh_my_brain::cognition::*;
use serde_json::json;
use std::{path::PathBuf, time::Instant};

fn evidence(id: Id, at: i64) -> Observation {
    Observation {
        record: Edit::Put(Fact::link(id, id, Kind::Requires, id + 1)),
        source: "sample".into(),
        observed: at,
        until: 100000,
    }
}
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args_os().skip(1);
    let mode = args.next().unwrap().to_string_lossy().into_owned();
    let path = PathBuf::from(args.next().unwrap());
    assert!(!path.is_symlink());
    if mode == "measure" || mode == "init" {
        assert!(!path.exists());
    } else {
        assert!(path.is_file());
    }
    let mut k = Kernel::open(&path)?;
    match mode.as_str() {
        "measure" | "prepared" => {
            const N: Id = 1024;
            let empty = path.metadata()?.len();
            let start = Instant::now();
            for id in 1..=N {
                assert!(k.observe_versioned(&evidence(id, 10), 10, 1)?);
            }
            let new_ns = start.elapsed().as_nanos();
            let first = path.metadata()?.len();
            let start = Instant::now();
            for id in 1..=N {
                assert!(k.observe_versioned(&evidence(id, 11), 11, 2)?);
            }
            let refresh_ns = start.elapsed().as_nanos();
            let start = Instant::now();
            for seq in 3..=N + 2 {
                assert!(k.observe_versioned(&evidence(1, 12), 12, i64::from(seq))?);
            }
            let repeat_ns = start.elapsed().as_nanos();
            drop(k);
            println!(
                "{}",
                json!({"n":N,"empty":empty,"first":first,"final":path.metadata()?.len(),"new_ns":new_ns,"refresh_ns":refresh_ns,"repeat_ns":repeat_ns})
            );
        }
        "init" => {
            let mut p = Policy::reader("reader", 1, 1, 100000, []);
            p.objects = None;
            p.relations = None;
            p.write = true;
            k.install(&p)?;
            let ctx = Context {
                subject: "reader",
                task: "seed",
                now: 10,
            };
            let mut changes = (1..=3)
                .map(|id| {
                    Edit::Put(Fact::object(
                        id,
                        Class::Entity("node".into()),
                        format!("entry-{id}"),
                    ))
                })
                .collect::<Vec<_>>();
            changes.extend([evidence(1, 11).record, evidence(2, 11).record]);
            k.apply(
                &ctx,
                &Batch {
                    at: k.stamp(&ctx)?,
                    changes,
                    evidence: "seed".into(),
                },
            )?;
            for id in 1..=2 {
                assert!(k.observe_versioned(&evidence(id, 11), 11, 1)?);
            }
        }
        "unrelated" => {
            for id in 50..=60 {
                assert!(k.observe_versioned(&evidence(id, 13), 13, 1)?);
            }
        }
        "dispute" => {
            let conflict = Observation {
                record: Edit::Remove(Key::Link(1)),
                ..evidence(1, 14)
            };
            assert!(matches!(
                k.observe_versioned(&conflict, 14, 1),
                Err(Fault::Conflict)
            ));
        }
        "clear" => {
            assert!(k.observe_versioned(&evidence(1, 15), 15, 2)?);
        }
        "withdraw" => {
            let ended = Observation {
                record: Edit::Remove(Key::Link(1)),
                ..evidence(1, 16)
            };
            assert!(k.observe_versioned(&ended, 16, 3)?);
        }
        _ => panic!("unknown experiment"),
    }
    Ok(())
}
