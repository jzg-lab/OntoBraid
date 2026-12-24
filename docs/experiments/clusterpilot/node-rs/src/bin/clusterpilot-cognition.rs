//! Owner web reader. A single process retains cursors across bounded requests.
//! Only the reviewed release projection enters this database. No local pilot,
//! arbitrary paths, browser grants, admin commands or device calls.
use clusterpilot_node::cognition::*;
use serde_json::{Value, json};
use std::io::{self, BufRead, Write};
use std::time::{SystemTime, UNIX_EPOCH};

fn now() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs() as i64
}

fn reader(facts: Vec<Fact>) -> Outcome<Kernel> {
    let mut kernel = Kernel::open(":memory:")?;
    let load = Context {
        subject: "release",
        task: "import",
        now: now(),
    };
    let policy = Policy {
        subject: load.subject.into(),
        version: 1,
        issued: 1,
        until: i64::MAX,
        objects: None,
        relations: None,
        fields: None,
        wiki: true,
        evidence: true,
        write: true,
        editable: None,
        confirm: false,
        audit: false,
    };
    kernel.install(&policy)?;
    kernel.apply(
        &load,
        &Batch {
            at: kernel.stamp(&load)?,
            evidence: "ClusterPilot · 项目登记、云区域与发布记录".into(),
            changes: facts.into_iter().map(Edit::Put).collect(),
        },
    )?;
    // Drop import rights before accepting even the first web request.
    kernel.install(&Policy {
        version: 2,
        write: false,
        ..policy
    })?;
    Ok(kernel)
}

fn answer(k: &mut Kernel, line: &[u8]) -> Outcome<Value> {
    let c = Context {
        subject: "release",
        task: "view",
        now: now(),
    };
    if line == br#""workspace""# {
        let focus = k
            .query(
                &c,
                Query::Plane {
                    plane: Plane::Entities,
                    after: None,
                    limit: 1,
                },
            )?
            .nodes
            .first()
            .map(|n| n.id);
        return Ok(json!({"at": k.stamp(&c)?, "focus": focus, "demo":false, "published":true}));
    }
    let request = serde_json::from_slice::<Request>(line)?;
    match request {
        Request::Read(_)
        | Request::Map(_)
        | Request::Levels
        | Request::Project(_)
        | Request::Atlas(_)
        | Request::Patterns(_)
        | Request::PatternsWithout { .. } => Ok(serde_json::to_value(k.dispatch(&c, request)?)?),
        _ => Err(Fault::Denied),
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut k = reader(serde_json::from_slice(&std::fs::read("project.json")?)?)?;
    let mut out = io::stdout().lock();
    for input in io::stdin().lock().lines() {
        let line = input?;
        if line.len() > 131072 {
            return Err("oversized request".into());
        }
        let result = answer(&mut k, line.as_bytes()).unwrap_or_else(|e| {
            json!({"error":match e {
                Fault::Denied => "denied",
                Fault::Stale => "stale",
                Fault::Storage(_) => "storage_unavailable",
                _ => "invalid_request",
            }})
        });
        writeln!(out, "{result}")?;
        out.flush()?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn web_reads_use_the_kernel_and_cannot_change_the_import() {
        let mut k = reader(vec![Fact::Object {
            id: 9,
            class: Class::Entity("project".into()),
            name: "Project".into(),
            aliases: vec![],
        }])
        .unwrap();
        let initial = answer(&mut k, br#""workspace""#).unwrap();
        assert_eq!(initial["focus"], 9);
        let at = &initial["at"];
        let read = json!({"project":{"focus":{"id":9,"at":at},"depth":1,
                            "budget":{"scans":32,"output":10},"folded":[]}});
        assert_eq!(
            answer(&mut k, read.to_string().as_bytes()).unwrap()["scene"]["view"]["nodes"][0]["name"],
            "Project"
        );
        let edit = json!({"apply":{"at":at,"evidence":"web","changes":[{"put":{"type":"wiki","object":9,"text":"edit"}}]}});
        assert!(matches!(
            answer(&mut k, edit.to_string().as_bytes()),
            Err(Fault::Denied)
        ));
        for call in [
            r#""history""#,
            r#"{"pilot":{}}"#,
            r#"{"undo":{}}"#,
            r#"{"assistant":"ask"}"#,
        ] {
            assert!(answer(&mut k, call.as_bytes()).is_err());
        }
        assert_eq!(answer(&mut k, br#""workspace""#).unwrap(), initial);
    }
}
