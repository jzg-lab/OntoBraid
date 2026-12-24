//! A separate process checks its own synthetic registry and service grants.
//! The local harness supplies a fixed authenticated principal; there is no network.
use clusterpilot_node::access::{Action, Principal, Rule};
use serde::Deserialize;
use serde_json::{Value, json};
use std::io;

#[rustfmt::skip]
#[path = "../../../../../node-rs/src/projects.rs"]
mod projects;

fn valid_hex(s: &str, len: usize) -> bool {
    s.len() == len && s.bytes().all(|b| b.is_ascii_hexdigit())
}

fn invalid(msg: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidInput, msg)
}

#[derive(Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
struct Registration {
    project: u32,
    host: u32,
    replica: u32,
    service_key: String,
    node: String,
    generation: u64,
    version: u64,
    until: i64,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    request: String,
    registration: Registration,
    until: i64,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Registry {
    now: i64,
    floor: u64,
    copies: Vec<Registration>,
    grants: Vec<String>,
}

fn read(path: &std::path::Path, registry: Registry, req: Request) -> Result<Value, &'static str> {
    let slot = req.registration;
    let key = format!("slot-{}", slot.replica);
    if slot.service_key != key
        || !registry.copies.contains(&slot)
        || registry.now >= req.until.min(slot.until)
    {
        return Err("stale");
    }
    let principal = Principal {
        source: "lab",
        agent: "reader",
    };
    let rule = Rule {
        principal,
        node: "node",
        version: 1,
        expires: Some(45),
    };
    if !rule.admits(
        principal,
        &slot.node,
        Action::Revision(&key),
        registry.now,
        registry.floor,
        |action| matches!(action, Action::Revision(k) if registry.grants.iter().any(|s|s==k)),
    ) {
        return Err("denied");
    }
    let revision = projects::sample(&path.join(&key))?;
    Ok(
        json!({"request":req.request,"service":key,"replica":slot.replica,
        "project":slot.project,"host":slot.host,"generation":slot.generation,
        "version":slot.version,"node":slot.node,"observed":registry.now,"revision":revision}),
    )
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let dir = std::env::current_dir()?;
    let scratch = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("scratch");
    if dir.parent() != Some(scratch.as_path()) {
        return Err("local fixture only".into());
    }
    let registry = serde_json::from_slice(&std::fs::read(dir.join("receiver.json"))?)?;
    let request = serde_json::from_reader(io::stdin().lock())?;
    println!(
        "{}",
        read(&dir, registry, request).unwrap_or_else(|e| json!({"error":e}))
    );
    Ok(())
}
