//! Trusted local host. The harness provides the task and scope at process start.
//! Only read requests are accepted. One process per task keeps cursors private.
use clusterpilot_node::cognition::*;
use serde_json::json;
use std::{
    env,
    io::{self, BufRead},
    path::Path,
    time::{SystemTime, UNIX_EPOCH},
};

fn now() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_secs() as i64
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = env::args().collect::<Vec<_>>();
    let [_, dir, mode, task] = args.as_slice() else {
        return Err("expected fixture, scope, task".into());
    };
    let path = Path::new(dir).canonicalize()?;
    let scratch = Path::new(env!("CARGO_MANIFEST_DIR")).join("scratch");
    if !path.starts_with(&scratch)
        || std::fs::read_to_string(path.join("workspace.kind"))? != "local-cognition-v1\n"
    {
        return Err("lab workspaces only".into());
    }
    let mut k = Kernel::open(path.join("graph.sqlite"))?;
    let subject = match mode.as_str() {
        "setup-deep" | "setup-busy" => {
            let extra = if mode == "setup-busy" { 56 } else { 0 };
            let mut p = Policy::reader("full", 1, now() - 1, now() + 3600, 101..=116 + extra);
            p.relations = Some((201..=214 + extra).collect());
            k.install(&p)?;
            return Ok(());
        }
        "setup" => {
            for (name, hidden) in [("full", None), ("limited", Some(22))] {
                let mut p = Policy::reader(
                    name,
                    1,
                    now() - 1,
                    now() + 3600,
                    (21..=28).filter(|i| Some(*i) != hidden),
                );
                p.relations = Some((31..=36).collect());
                k.install(&p)?;
            }
            return Ok(());
        }
        "full" | "limited" => mode.as_str(),
        _ => return Err("unknown scope".into()),
    };
    let mut ctx = Context {
        subject,
        task,
        now: now(),
    };
    let initial = k.stamp(&ctx)?;
    for line in io::stdin().lock().lines().take(24) {
        let line = line?;
        let request = serde_json::from_str::<Request>(&line);
        ctx.now = now();
        let out = match request {
            Ok(Request::Stamp) => json!({"stamp":k.stamp(&ctx)?}),
            Ok(Request::Read(
                q @ (Query::Search { .. }
                | Query::ResolveName { .. }
                | Query::Explore { .. }
                | Query::Resume { .. }
                | Query::Dependencies { .. }
                | Query::DependencyRoute { .. }
                | Query::Relation { .. }),
            )) => match k.dispatch(&ctx, Request::Read(q)) {
                Ok(reply) => json!(reply),
                Err(Fault::Stale) => json!({"error":"stale"}),
                Err(Fault::Denied) => json!({"error":"denied"}),
                Err(Fault::Invalid(_)) => json!({"error":"invalid"}),
                Err(e) => return Err(e.into()),
            },
            _ => json!({"error":"unsupported"}),
        };
        println!("{out}");
    }
    if initial != k.stamp(&ctx)? {
        return Err("stamp changed".into());
    }
    Ok(())
}
