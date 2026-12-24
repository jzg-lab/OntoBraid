//! Offline reviewer only. Not linked into the agent tools.
use clusterpilot_node::cognition::*;
use serde_json::json;
use std::{
    env,
    path::Path,
    time::{SystemTime, UNIX_EPOCH},
};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = env::args().collect();
    let [_, dir, actor, tasks @ ..] = args.as_slice() else {
        return Err("expected fixture, actor, tasks".into());
    };
    let path = Path::new(dir).canonicalize()?;
    if !path.starts_with(Path::new(env!("CARGO_MANIFEST_DIR")).join("scratch")) {
        return Err("expected isolated workspace".into());
    }
    let k = Kernel::open(path.join("graph.sqlite"))?;
    let mut c = Context {
        subject: "reviewer",
        task: "summary",
        now: SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs() as i64,
    };
    let usage = k.concept_usage(&c, actor, tasks)?;
    let mut lookups = 0;
    for t in tasks {
        c.task = t;
        let j = k.journal(&c)?;
        if !j.operations.is_empty()
            || j.actions
                .iter()
                .any(|a| a.actor != *actor || !matches!(a.event, Event::Lookup { .. }))
        {
            return Err("unexpected event".into());
        }
        lookups += j.actions.len();
    }
    println!(
        "{}",
        json!({"questions":usage.questions,"used":usage.used,"unknown":usage.unknown,"lookups":lookups,"revision":usage.at.revision})
    );
    Ok(())
}
