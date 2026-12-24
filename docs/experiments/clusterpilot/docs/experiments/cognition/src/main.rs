//! Host for synthetic workspaces. Stdin is trusted only by the local runner.
//! No device transport, secrets, caller-supplied paths or external graph handles.
use clusterpilot_node::access::{Principal, Rule};
use clusterpilot_node::cognition::*;
use serde_json::{Value, json};
use std::io::{self, BufRead};

// Same revision reader and two small crate helpers as the node binary.
#[rustfmt::skip]
#[path = "../../../../node-rs/src/projects.rs"]
mod projects;

fn valid_hex(s: &str, len: usize) -> bool {
    s.len() == len && s.bytes().all(|b| b.is_ascii_hexdigit())
}

fn invalid(msg: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidInput, msg)
}

fn ctx(actor: &'static str, t: i64) -> Context<'static> {
    Context {
        subject: actor,
        task: "trial",
        now: t,
    }
}

fn dispatch(k: &mut Kernel, v: Value) -> Outcome<Value> {
    let host = ctx("catalog", 10);
    let reader = ctx("reader", 20);
    match v["op"].as_str().unwrap_or("") {
        "usage" => {
            let review = ctx("reviewer", 30);
            let usage = k.concept_usage(&review, reader.subject, &[reader.task.to_owned()])?;
            Ok(json!({"questions":usage.questions,"used":usage.used,"unknown":usage.unknown}))
        }
        "audit" => {
            let project: Id = serde_json::from_value(v["project"].clone())?;
            let relay: Id = serde_json::from_value(v["relay"].clone())?;
            let executor: Id = serde_json::from_value(v["executor"].clone())?;
            let subject = Context {
                task: "check",
                ..ctx("catalog", 25)
            };
            let reviewer = Context {
                task: "check",
                ..ctx("reviewer", 30)
            };
            let wrong = Fact::link(8000, project, Kind::Builds, relay);
            let key = wrong.key();
            let batch = Batch {
                at: k.stamp(&subject)?,
                evidence: "front-note".into(),
                changes: vec![Edit::Put(wrong.clone())],
            };
            k.apply(&subject, &batch)?;
            k.receipt(
                &subject,
                Receipt {
                    request: "q2".into(),
                    initiator: project,
                    relay: Some(relay),
                    executor,
                    observed: 24,
                    inspected: vec![key.clone()],
                },
            )?;
            let state = v["registration"].as_str().unwrap_or("");
            let mut observations = vec![];
            if state != "unknown" {
                let obs = Observation {
                    record: if state == "valid" {
                        Edit::Put(wrong)
                    } else {
                        Edit::Remove(key.clone())
                    },
                    source: "registration".into(),
                    observed: 26,
                    until: if state == "expired" { 29 } else { 49 },
                };
                k.observe(&obs, 30)?;
                observations.push(obs);
            }
            let before = k.journal(&reviewer)?;
            let review = k.review(&reviewer)?;
            let changed = k.reconcile(&reviewer, &key)?.is_some();
            let after = k.journal(&reviewer)?;
            Ok(json!({"journal":before,"observations":observations,
                "verdict":review.findings,"changed":changed,"after":after}))
        }
        "write" => {
            let facts: Vec<Fact> = serde_json::from_value(v["facts"].clone())?;
            let b = Batch {
                at: k.stamp(&host)?,
                evidence: "synthetic".into(),
                changes: facts.into_iter().map(Edit::Put).collect(),
            };
            Ok(json!(k.apply(&host, &b)?))
        }
        "overview" => Ok(json!(k.query(
            &reader,
            Query::Overview {
                limit: 128,
                after: None
            }
        )?)),
        "walk" => {
            let steps: Vec<Hop> = serde_json::from_value(v["steps"].clone())?;
            let r = Reference {
                at: k.stamp(&reader)?,
                id: serde_json::from_value(v["id"].clone())?,
            };
            Ok(json!(k.query(
                &reader,
                Query::Explore {
                    walk: Walk {
                        root: r,
                        steps,
                        repeat: false
                    },
                    budget: Budget {
                        scans: 128,
                        output: 64
                    }
                }
            )?))
        }
        "details" => {
            let r = Reference {
                at: k.stamp(&reader)?,
                id: serde_json::from_value(v["id"].clone())?,
            };
            Ok(json!(k.query(
                &reader,
                Query::Details {
                    object: r,
                    wiki: false
                }
            )?))
        }
        "check" => {
            let slot: Id = serde_json::from_value(v["id"].clone())?;
            let key = format!("slot-{slot}");
            let keys: Vec<String> = serde_json::from_value(v["grants"].clone())?;
            let reg = Registration {
                project: serde_json::from_value(v["project"].clone())?,
                replica: slot,
                host: serde_json::from_value(v["host"].clone())?,
                node: "node".into(),
                service_key: key,
                generation: 1,
                version: 1,
                until: 45,
            };
            let r = Reference {
                at: k.stamp(&reader)?,
                id: slot,
            };
            let choice = k.select(&reader, &r, &reg)?;
            let mut current = reg;
            if v["replacement"] == true {
                current.generation += 1;
            }
            let principal = Principal {
                source: "lab",
                agent: "reader",
            };
            k.recheck_read(
                &reader,
                &choice,
                &current,
                ReadCheck {
                    principal,
                    rule: Rule {
                        principal,
                        node: "node",
                        version: 1,
                        expires: Some(45),
                    },
                    floor: if v["revoked"] == true { 2 } else { 1 },
                    granted: &keys,
                },
            )?;
            if v["ticket"] == true {
                Ok(json!({"registration":current, "until":choice.until}))
            } else if v["fixture"] == true {
                let cwd = std::env::current_dir().map_err(|_| Fault::Denied)?;
                let scratch = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("scratch");
                if cwd.parent() != Some(scratch.as_path()) {
                    return Err(Fault::Denied);
                }
                let path = cwd.join(&current.service_key);
                let revision = projects::sample(&path).map_err(Fault::Invalid)?;
                Ok(json!({"project":current.service_key, "revision":revision}))
            } else {
                Ok(json!("pass"))
            }
        }
        _ => Err(Fault::Denied),
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut k = Kernel::open(":memory:")?;
    for subject in ["catalog", "reader", "reviewer"] {
        k.install(&Policy {
            subject: subject.into(),
            version: 1,
            issued: 1,
            until: 100,
            objects: None,
            relations: None,
            fields: None,
            wiki: subject == "reviewer",
            evidence: subject == "reviewer",
            write: subject != "reader",
            editable: None,
            audit: subject == "reviewer",
            confirm: false,
        })?;
    }
    for line in io::stdin().lock().lines() {
        let reply = match dispatch(&mut k, serde_json::from_str(&line?)?) {
            Ok(data) => data,
            Err(Fault::Denied) => json!({"fault":"denied"}),
            Err(Fault::Stale) => json!({"fault":"stale"}),
            Err(_) => json!({"fault":"invalid"}),
        };
        println!("{reply}");
    }
    Ok(())
}
