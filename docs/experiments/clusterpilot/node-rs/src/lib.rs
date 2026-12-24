//! Per-device offline verifier and loopback bridge for a pre-approved node
//! service. Device keys never travel or become mesh administrator credentials.
#![forbid(unsafe_code)]
#[path = "device/bridge.rs"]
mod bridge;
#[path = "device/policy.rs"]
mod policy;
#[path = "bin/shared/state_io.rs"]
mod state_io;
#[path = "device/store.rs"]
mod store;
#[cfg(test)]
#[path = "device/tests.rs"]
mod tests;
#[path = "device/tls.rs"]
mod tls;

pub mod membership;
mod network;
pub use network::network_command;

use serde_json::{Value, json};
use state_io::{Result, bad, decode};
use std::path::Path;
use store::Store;

pub use bridge::ingress::{DeviceClient, DeviceReads, DeviceStore, VerifiedRead};

fn now() -> i64 {
    time::OffsetDateTime::now_utc().unix_timestamp()
}

pub async fn device_command(args: &[String]) -> Result<Value> {
    let [cmd, dir, rest @ ..] = args else {
        return Err(bad("expected command and device directory"));
    };
    let d = Path::new(dir);
    match (cmd.as_str(), rest) {
        ("authority", [net]) => store::create(d, net, None),
        ("enroll", [net, who, root]) => store::create(d, net, Some((who, Path::new(root)))),
        ("sign", [policy]) => Store::open(d)?.publish(decode(Path::new(policy))?, now()),
        ("renew", []) => Store::open(d)?.refresh(now(), None),
        ("retire", [member, version]) => Store::open(d)?.refresh(
            now(),
            Some((
                member,
                version
                    .parse()
                    .map_err(|_| bad("expected current version"))?,
            )),
        ),
        ("apply", [input]) => Store::open(d)?.apply(decode(Path::new(input))?, now()),
        ("check", []) => Store::open(d)?.status(now()),
        ("serve", [profile]) => {
            bridge::serve(d, decode(Path::new(profile))?).await?;
            Ok(json!({}))
        }
        _ => Err(bad(
            "expected authority, enroll, sign, renew, retire, apply, check or serve",
        )),
    }
}
pub mod access;
pub mod controller;
pub mod support;
pub use network::interface;
pub mod answers;
pub mod cognition;
pub mod maintenance;
pub mod operator;
