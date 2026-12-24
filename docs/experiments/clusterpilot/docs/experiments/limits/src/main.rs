//! Trusted, short-lived fixture process. The model never sees stdin, policy,
//! simulated time, workspace stamps or kernel cursors.
use clusterpilot_node::cognition::*;
use serde_json::{Value, json};
use std::{
    io::{self, BufRead},
    time::Instant,
};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut lines = io::stdin().lock().lines();
    let config: Value = serde_json::from_str(&lines.next().ok_or("fixture missing")??)?;
    let db = tempfile::tempdir()?;
    let path = db.path().join("fixture.sqlite");
    let mut k = Kernel::open(&path)?;
    let writer = Context {
        subject: "builder",
        task: "fixture",
        now: 1,
    };
    let mut policy = Policy::reader("builder", 1, 1, 1000, []);
    policy.objects = None;
    policy.relations = None;
    policy.write = true;
    policy.confirm = true;
    k.install(&policy)?;
    let mut changes = Vec::new();
    for o in config["nodes"].as_array().ok_or("nodes")? {
        let (id, kind, name): (Id, String, String) = serde_json::from_value(o.clone())?;
        let class = match kind.as_str() {
            "@concept" => Class::Concept,
            "@group" => Class::Group,
            _ => Class::Entity(kind),
        };
        let aliases = config["aliases"]
            .get(id.to_string())
            .map(|a| serde_json::from_value(a.clone()))
            .transpose()?
            .unwrap_or_default();
        changes.push(Edit::Put(Fact::Object {
            id,
            class,
            name,
            aliases,
        }));
    }
    for o in config["edges"].as_array().ok_or("edges")? {
        let (id, source, kind, target, until): (Id, Id, Kind, Id, Option<i64>) =
            serde_json::from_value(o.clone())?;
        changes.push(Edit::Put(Fact::Link {
            id,
            source,
            kind,
            target,
            until,
        }));
    }
    let begin = Instant::now();
    for chunk in changes.chunks(60_000) {
        k.apply(
            &writer,
            &Batch {
                at: k.stamp(&writer)?,
                evidence: "synthetic inventory".into(),
                changes: chunk.to_vec(),
            },
        )?;
    }
    drop(changes);
    let mut policy = Policy::reader("viewer", 1, 1, 500, []);
    policy.objects = serde_json::from_value(config["visible"].clone())?;
    policy.relations = serde_json::from_value(config["allowed"].clone())?;
    k.install(&policy)?;
    if config["mapped"] == true {
        k.checkpoint()?;
        drop(k);
        k = Kernel::open(&path)?;
        assert!(k.mapping_limit().is_some());
    }
    let mut ctx = Context {
        subject: "viewer",
        task: "one-task",
        now: 100,
    };
    let at = k.stamp(&ctx)?;
    println!(
        "{}",
        json!({"at":at,"build_us":begin.elapsed().as_micros()})
    );
    // The ceiling is for the deterministic stress driver. Frontend calls
    // have a separate, smaller budget, enforced outside the model.
    for line in lines.take(100_000) {
        let line = line?;
        if line == "finish" {
            break;
        }
        // A trusted offline check can advance the fixture clock. No assistant
        // tool maps to this command.
        if line == "advance" {
            ctx.now = 200;
            println!("true");
            continue;
        }
        let q: Query = serde_json::from_str(&line)?;
        if !matches!(
            &q,
            Query::Dependencies { .. }
                | Query::DependencyRoute { .. }
                | Query::Explore { .. }
                | Query::Resume { .. }
                | Query::Search { .. }
                | Query::ResolveName { .. }
                | Query::Relation { .. }
        ) {
            return Err("read operation outside the test".into());
        }
        let search = matches!(&q, Query::Search { .. } | Query::ResolveName { .. });
        let route = matches!(&q, Query::DependencyRoute { .. });
        let start = Instant::now();
        let result = k.dispatch(&ctx, Request::Read(q));
        let us = start.elapsed().as_micros();
        let out = match result {
            Ok(Reply::Answer(a)) => {
                assert_eq!(a.at, at);
                let objects = a
                    .nodes
                    .iter()
                    .map(|n| json!([n.id, n.class, n.name]))
                    .collect::<Vec<_>>();
                let links = a
                    .facts
                    .iter()
                    .map(|d| match &d.fact {
                        Fact::Link {
                            id,
                            source,
                            kind,
                            target,
                            ..
                        } => json!([id, source, kind, target]),
                        _ => panic!("unexpected result"),
                    })
                    .collect::<Vec<_>>();
                let mut value = json!({"nodes":objects,"links":links,"scans":a.scanned,"truncated":a.truncated,"cursor":a.cursor,"until":a.until,"unknown":a.unknown});
                if route {
                    value["decision"] = json!(a.decision);
                }
                if search {
                    value["after"] = json!(a.after);
                    value["matched"] =
                        json!(a.nodes.iter().map(|n| &n.matched).collect::<Vec<_>>());
                }
                value
            }
            Err(Fault::Denied) => json!({"error":"denied"}),
            Err(Fault::Stale) => json!({"error":"stale"}),
            Err(Fault::Invalid(_)) => json!({"error":"invalid"}),
            Err(e) => return Err(e.into()),
            Ok(_) => return Err("unexpected reply".into()),
        };
        println!("{}", json!({"us":us,"value":out}));
    }
    assert_eq!(at, k.stamp(&ctx)?);
    Ok(())
}
