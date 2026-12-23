//! One disposable Kernel per rollout and migration epoch. Reopen between questions.
use oh_my_brain::cognition::*;
use serde_json::{Value, json};
use std::{
    collections::BTreeMap,
    error::Error,
    io::{self, BufRead},
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;
fn put(k: &mut Kernel, c: &Context, facts: Vec<Fact>) -> Result<()> {
    k.apply(
        c,
        &Batch {
            at: k.stamp(c)?,
            evidence: "clbench-observation".into(),
            changes: facts.into_iter().map(Edit::Put).collect(),
        },
    )?;
    Ok(())
}

fn resolve(k: &mut Kernel, c: &Context, term: &str) -> Result<Option<Id>> {
    let a = k.query(
        c,
        Query::ResolveName {
            term: term.into(),
            class: Class::Concept,
            after: None,
            limit: 2,
        },
    )?;
    assert!(!a.truncated && a.nodes.len() <= 1);
    Ok(a.nodes.first().map(|n| n.id))
}

fn neighbors(
    k: &mut Kernel,
    c: &Context,
    id: Id,
    kind: Kind,
    direction: Direction,
) -> Result<Vec<Id>> {
    let root = Reference {
        at: k.stamp(c)?,
        id,
    };
    let a = k.query(
        c,
        Query::Explore {
            walk: Walk {
                root,
                steps: vec![Hop {
                    direction,
                    kind: Some(kind),
                }],
                repeat: false,
            },
            budget: Budget {
                scans: 10000,
                output: 512,
            },
        },
    )?;
    assert!(!a.truncated);
    Ok(a.nodes.iter().map(|n| n.id).filter(|x| *x != id).collect())
}

fn read(k: &mut Kernel, c: &Context, id: Id) -> Result<Value> {
    let object = Reference {
        at: k.stamp(c)?,
        id,
    };
    for d in k.query(c, Query::Details { object, wiki: true })?.facts {
        if let Fact::Wiki { object, text } = d.fact
            && object == id
        {
            return Ok(serde_json::from_str(&text)?);
        }
    }
    Err("missing note".into())
}

fn main() -> Result<()> {
    let file = std::env::args().nth(1).ok_or("missing graph")?;
    let first = !std::path::Path::new(&file).exists();
    let mut k = Kernel::open(file)?;
    if first {
        for actor in ["agent", "curator"] {
            let mut p = Policy::reader(actor, 1, 1, 1000, []);
            p.objects = None;
            p.relations = None;
            p.fields = None;
            p.wiki = true;
            p.write = true;
            p.audit = actor == "curator";
            p.evidence = p.audit;
            k.install(&p)?;
        }
    }
    let mut lines = io::stdin().lock().lines();
    let start: Value = serde_json::from_str(&lines.next().ok_or("start")??)?;
    let n = start["n"].as_u64().ok_or("position")? as u32;
    assert!((1..=40).contains(&n));
    let task = format!("attempt-{n}");
    let front = Context {
        subject: "agent",
        task: &task,
        now: 100 + n as i64,
    };
    let admin = Context {
        subject: "curator",
        ..front
    };
    let terms: Vec<String> = serde_json::from_value(start["terms"].clone())?;
    assert!(terms.len() <= 50);
    let review = start["review"] == true;
    k.begin_task(&front)?;
    let limit = start["pool"].as_u64().unwrap_or(3).clamp(1, 20) as usize;
    let mut counts = BTreeMap::new();
    let mut schema = Value::Null;
    if !first {
        let ids = neighbors(&mut k, &front, 1, Kind::Requires, Direction::Outgoing)?;
        assert_eq!(ids, vec![2]);
        schema = read(&mut k, &front, ids[0])?;
        for t in &terms {
            if let Some(id) = resolve(&mut k, &front, t)? {
                for item in neighbors(&mut k, &front, id, Kind::ConceptOf, Direction::Incoming)? {
                    assert!(item >= 101 && item < 100 + n);
                    *counts.entry(item).or_insert(0usize) += 1;
                }
            }
        }
    }
    let mut ranked: Vec<_> = counts.into_iter().map(|(id, hits)| (hits, id)).collect();
    ranked.sort_unstable();
    let mut good = vec![];
    let mut bad = vec![];
    for (_, id) in ranked.iter().rev() {
        let note = read(&mut k, &front, *id)?;
        if note["ok"] == true && good.len() < limit {
            good.push(note)
        } else if review && note["warning"] == true && bad.is_empty() {
            bad.push(note)
        }
        if good.len() == limit && (!review || !bad.is_empty()) {
            break;
        }
    }
    println!(
        "{}",
        json!({"schema":schema,"good":good,"bad":bad,"candidates":ranked.len()})
    );
    let end: Value = serde_json::from_str(&lines.next().ok_or("finish")??)?;
    if first {
        put(
            &mut k,
            &front,
            vec![
                Fact::object(1, Class::Entity("database".into()), "current"),
                Fact::object(2, Class::Entity("observation".into()), "structure"),
                Fact::Wiki {
                    object: 2,
                    text: end["schema"].to_string(),
                },
                Fact::link(1, 1, Kind::Requires, 2),
            ],
        )?;
    }
    let id = 100 + n;
    let mut note = end["note"].clone();
    if !note.is_null() {
        let mut facts = vec![
            Fact::object(id, Class::Entity("attempt".into()), &task),
            Fact::Wiki {
                object: id,
                text: note.to_string(),
            },
            Fact::link(100 + n, id, Kind::Requires, 1),
        ];
        for (i, t) in terms.iter().enumerate() {
            let key = 1000 + n * 100 + i as Id;
            let topic = match resolve(&mut k, &front, t)? {
                Some(existing) => existing,
                None => {
                    facts.push(Fact::object(key, Class::Concept, t));
                    key
                }
            };
            facts.push(Fact::link(key, id, Kind::ConceptOf, topic));
        }
        put(&mut k, &front, facts)?;
    }
    k.trace_tool(&front, "database-exploration", end["trace"].clone())?;
    k.end_task(&admin, TaskState::Completed)?;
    let journal = k.journal(&admin)?;
    let mut warned = false;
    if review {
        let trace = journal
            .actions
            .iter()
            .find_map(|a| match &a.event {
                Event::Tool { name, result } if name == "database-exploration" => Some(result),
                _ => None,
            })
            .ok_or("no trace")?;
        if !note.is_null() {
            let current = read(&mut k, &admin, id)?;
            let serialized = current.to_string();
            assert!(journal.operations.iter().any(|o|matches!(&o.delta.after,
                Some(Document{fact:Fact::Wiki{object,text},..}) if *object==id && *text==serialized)));
            assert_eq!(trace["correct"], current["ok"]);
            assert_eq!(trace["query"], current["query"]);
            assert_eq!(current, note);
            if trace["correct"] == false {
                note["warning"] = json!(true);
                let mut correction = Context {
                    task: &format!("check-{n}"),
                    ..admin
                };
                correction.now = front.now;
                put(
                    &mut k,
                    &correction,
                    vec![Fact::Wiki {
                        object: id,
                        text: note.to_string(),
                    }],
                )?;
                warned = true;
            }
        }
        k.review_task(&admin)?;
    }
    println!(
        "{}",
        json!({"operations":journal.operations.len(),"actions":journal.actions.len(),
        "reviewed":review,"marked":warned,"revision":k.stamp(&front)?.revision})
    );
    Ok(())
}
