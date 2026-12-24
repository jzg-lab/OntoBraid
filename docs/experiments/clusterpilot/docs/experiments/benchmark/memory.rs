//! Owner-side disposable test client for public Kernel APIs only.
//! No expected answers, real database addresses or external calls.
use clusterpilot_node::cognition::*;
use serde_json::{Value, json};
use std::{error::Error, io, time::Instant};

mod design;

type Result<T> = std::result::Result<T, Box<dyn Error>>;

fn editor(task: &str) -> Context<'_> {
    Context {
        subject: "editor",
        task,
        now: 100,
    }
}

fn install(k: &mut Kernel, scope: &Value) -> Result<()> {
    let mut owner = Policy::reader("editor", 1, 1, 1000, []);
    owner.objects = None;
    owner.relations = None;
    owner.fields = None;
    owner.audit = true;
    owner.evidence = true;
    owner.wiki = true;
    owner.write = true;
    owner.confirm = true;
    k.install(&owner)?;
    let mut guest = Policy::reader("viewer", 1, 1, 1000, [21]);
    guest.fields = None;
    if !scope.is_null() {
        guest.objects = serde_json::from_value(scope["objects"].clone())?;
        guest.fields = serde_json::from_value(scope["fields"].clone())?;
        guest.relations = serde_json::from_value(scope["relations"].clone())?;
    }
    k.install(&guest)?;
    Ok(())
}

fn apply(k: &mut Kernel, task: &str, changes: Vec<Edit>) -> Result<()> {
    let ctx = editor(task);
    k.apply(
        &ctx,
        &Batch {
            at: k.stamp(&ctx)?,
            evidence: "temporary scenario".into(),
            changes,
        },
    )?;
    Ok(())
}

fn seed(k: &mut Kernel) -> Result<()> {
    let mut facts = vec![
        Fact::object(7, Class::Concept, "热备"),
        Fact::object(8, Class::Concept, "异地"),
        Fact::link(10, 21, Kind::ConceptOf, 7),
        Fact::link(11, 22, Kind::ConceptOf, 7),
        Fact::link(12, 21, Kind::ConceptOf, 8),
        Fact::Define {
            object: 7,
            field: "rto".into(),
            definition: Definition {
                format: DataType::Number,
                unit: Some("min".into()),
                meaning: "恢复耗时".into(),
                required: true,
            },
        },
    ];
    for id in [21, 22] {
        facts.push(Fact::object(
            id,
            Class::Entity("device".into()),
            format!("备份机 {id}"),
        ));
        facts.push(Fact::Attribute {
            object: id,
            field: "rto".into(),
            unit: Some("min".into()),
            value: json!(id - 20),
        });
    }
    apply(k, "seed", facts.into_iter().map(Edit::Put).collect())
}

fn usage(k: &mut Kernel, action: &str, file: &std::path::Path) -> Result<Value> {
    seed(k)?;
    let count = match action {
        "batch" => 256,
        "overflow" => 257,
        "rare" => 1000,
        "missing" | "remove" | "unrelated" => 3,
        _ => 1,
    };
    let names: Vec<_> = (0..count).map(|i| format!("q-{i}")).collect();
    let actor = if matches!(action, "actors" | "restricted") {
        "viewer"
    } else {
        "editor"
    };
    let mut samples = vec![];
    let mut queries = 0;
    let mut journal = vec![];
    for (index, task) in names.iter().enumerate() {
        if action == "missing" && index == 2 {
            continue;
        }
        let ctx = Context {
            subject: actor,
            ..editor(task)
        };
        if matches!(action, "remove" | "unrelated") && index > 0 {
            let (id, concept) = if action == "remove" { (10, 7) } else { (12, 8) };
            let edit = if index == 1 {
                Edit::Remove(Key::Link(id))
            } else {
                Edit::Put(Fact::link(id, 21, Kind::ConceptOf, concept))
            };
            apply(k, "simulate", vec![edit])?;
        }
        let repeat = match action {
            "retry" => 6,
            "search" | "both" | "actors" | "browse" => 2,
            "limit" => 1024,
            "late" | "early" => 1025,
            _ => 1,
        };
        for turn in 0..repeat {
            let op = match action {
                "browse" if turn == 0 => "overview",
                "browse" => "details",
                "missing" if index == 1 => "details",
                "rare" if index % 250 != 249 => "search",
                "search" => "search",
                "actors" if turn == 1 => "search",
                "late" | "limit" if turn + 1 != repeat => "search",
                "early" if turn != 0 => "search",
                "empty" | "retry" | "restricted" => "filter",
                "both" if turn == 1 => "other",
                _ => "members",
            };
            let c = if action == "actors" && turn == 0 {
                editor(task)
            } else {
                ctx.clone()
            };
            let at = k.stamp(&c)?;
            let budget = Budget {
                scans: 32,
                output: if action == "pages" { 1 } else { 16 },
            };
            let mut q = match op {
                "overview" => Query::Overview {
                    after: None,
                    limit: 32,
                },
                "details" => Query::Details {
                    object: Reference { at, id: 21 },
                    wiki: false,
                },
                "search" => Query::Search {
                    term: "热备".into(),
                    after: None,
                    limit: 10,
                },
                "filter" => Query::Filter {
                    at,
                    candidates: vec![21, 21],
                    conditions: vec![Condition {
                        field: "rto".into(),
                        unit: Some("min".into()),
                        test: Test::AtMost(if action == "empty" { 0 } else { 5 }),
                    }],
                },
                _ => Query::Explore {
                    walk: Walk {
                        root: Reference {
                            at,
                            id: if op == "other" { 8 } else { 7 },
                        },
                        steps: vec![Hop {
                            direction: Direction::Incoming,
                            kind: Some(Kind::ConceptOf),
                        }],
                        repeat: false,
                    },
                    budget,
                },
            };
            loop {
                let result = k.query(&c, q)?;
                queries += 1;
                samples.push(json!([
                    task,
                    c.subject,
                    op,
                    result.nodes.iter().map(|x| x.id).collect::<Vec<_>>(),
                    result
                        .facts
                        .iter()
                        .map(|x| x.fact.key())
                        .collect::<Vec<_>>(),
                    result.unknown,
                    result.truncated
                ]));
                let Some(cursor) = result.cursor else { break };
                q = Query::Resume { cursor, budget };
            }
        }
        if action != "denied" {
            let log = k.journal(&editor(task))?;
            journal.push(json!([
                task,
                log.actions
                    .into_iter()
                    .map(|a| json!([a.actor, a.event]))
                    .collect::<Vec<_>>()
            ]));
        }
    }
    k.checkpoint()?;
    let k = Kernel::open(file)?;
    let review = Context {
        subject: if action == "denied" {
            "viewer"
        } else {
            "editor"
        },
        ..editor("review")
    };
    let at = k.stamp(&review)?;
    let mut reports = vec![];
    for chunk in names.chunks(if action == "overflow" { 257 } else { 256 }) {
        let mut cohort = chunk.to_vec();
        if action == "retry" {
            cohort.push(names[0].clone());
        }
        let result = match k.concept_usage(&review, actor, &cohort) {
            Ok(data) => json!(data),
            Err(Fault::Denied) => json!({"error":"denied"}),
            Err(Fault::Invalid(_)) => json!({"error":"invalid"}),
            Err(e) => return Err(e.into()),
        };
        reports.push(json!({"tasks":cohort, "result":result}));
    }
    Ok(
        json!({"samples":samples,"queries":queries,"journals":journal,"reports":reports,
              "unchanged":k.stamp(&review)? == at,"edits":k.journal(&editor("simulate"))?.operations}),
    )
}

fn main() -> Result<()> {
    let config: Value = serde_json::from_reader(io::stdin())?;
    let dir = tempfile::tempdir()?;
    let file = dir.path().join("fixture.sqlite");
    let mut k = Kernel::open(&file)?;
    install(&mut k, &config["scope"])?;
    let start = Instant::now();
    let mut record = match config["suite"].as_str() {
        Some("memory") => usage(&mut k, config["action"].as_str().ok_or("action")?, &file)?,
        Some("design") => design::exercise(&mut k, &config, &file)?,
        _ => return Err("unknown suite".into()),
    };
    record["us"] = json!(start.elapsed().as_micros());
    println!("{record}");
    Ok(())
}
