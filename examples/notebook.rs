//! A private, ephemeral host for trusted benchmark adapters. Never accept
//! credentials, policy updates, tool calls, or an arbitrary database location.
use oh_my_brain::cognition::*;
use serde::Deserialize;
use serde_json::Value;
use std::error::Error;
use std::io::{self, BufRead, Write};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Note {
    topic: String,
    value: Value,
}

fn main() -> Result<(), Box<dyn Error>> {
    let mut k = Kernel::open(":memory:")?;
    let mut policy = Policy::reader("reader", 1, 1, i64::MAX, []);
    policy.objects = None;
    policy.relations = None;
    policy.fields = None;
    policy.wiki = true;
    policy.write = true;
    k.install(&policy)?;
    let mut stdout = io::stdout().lock();
    for (index, line) in io::stdin().lock().lines().enumerate() {
        let input: Note = serde_json::from_str(&line?)?;
        let key = format!("observation-{}", index + 1);
        let ctx = Context {
            subject: "reader",
            task: &key,
            now: index as i64 + 2,
        };
        let mut changes = Vec::new();
        let root_result = k.query(
            &ctx,
            Query::ResolveName {
                term: input.topic.clone(),
                class: Class::Concept,
                after: None,
                limit: 2,
            },
        )?;
        let id = u32::try_from(2 * index + 1)?;
        let root = match root_result.nodes.as_slice() {
            [] => {
                changes.push(Fact::object(id + 1, Class::Concept, &input.topic));
                id + 1
            }
            [one] => one.id,
            _ => return Err("ambiguous concept".into()),
        };
        changes.extend([
            Fact::object(id, Class::Entity("observation".into()), &key),
            Fact::Wiki {
                object: id,
                text: input.value.to_string(),
            },
            Fact::link(id, id, Kind::ConceptOf, root),
        ]);
        k.apply(
            &ctx,
            &Batch {
                at: k.stamp(&ctx)?,
                evidence: key.clone(),
                changes: changes.into_iter().map(Edit::Put).collect(),
            },
        )?;
        let at = k.stamp(&ctx)?;
        let result = k.query(
            &ctx,
            Query::Explore {
                walk: Walk {
                    root: Reference {
                        at: at.clone(),
                        id: root,
                    },
                    steps: vec![Hop {
                        direction: Direction::Incoming,
                        kind: Some(Kind::ConceptOf),
                    }],
                    repeat: false,
                },
                budget: Budget {
                    scans: 5000,
                    output: 512,
                },
            },
        )?;
        if result.truncated {
            return Err("history exceeds trial budget".into());
        }
        let mut history = Vec::new();
        for obj in result.nodes {
            if obj.id == root {
                continue;
            }
            let found = k.query(
                &ctx,
                Query::Details {
                    object: Reference {
                        at: at.clone(),
                        id: obj.id,
                    },
                    wiki: true,
                },
            )?;
            for d in found.facts {
                if let Fact::Wiki { object, text } = d.fact
                    && object == obj.id
                {
                    history.push((obj.id, serde_json::from_str::<Value>(&text)?));
                }
            }
        }
        history.sort_by_key(|item| item.0);
        if history.last().map(|x| &x.1) != Some(&input.value) {
            return Err("write/read divergence".into());
        }
        serde_json::to_writer(
            &mut stdout,
            &history.into_iter().map(|x| x.1).collect::<Vec<_>>(),
        )?;
        writeln!(stdout)?;
        stdout.flush()?;
    }
    Ok(())
}
