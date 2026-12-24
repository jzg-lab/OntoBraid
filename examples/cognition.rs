//! Synthetic local workspace only. No devices, model, listener, or permanent files.
use ontobraid::cognition::*;
use serde_json::json;
use std::io::{self, BufRead, Write};

fn policy(subject: &str) -> Policy {
    Policy {
        subject: subject.into(),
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
        audit: subject == "reviewer",
    }
}
fn task(subject: &'static str, task: &'static str, now: i64) -> Context<'static> {
    Context { subject, task, now }
}
fn seed() -> Vec<Fact> {
    use Class::*;
    use Kind::*;
    let object = |id, t: &str, label: &str| Fact::object(id, Entity(t.into()), label);
    vec![
        object(1, "project", "官网"),
        object(2, "replica", "预览副本"),
        object(3, "replica", "发布副本"),
        object(20, "device", "东京机 20"),
        object(21, "device", "东京机 21"),
        object(30, "device", "香港中继"),
        object(31, "person", "本人"),
        object(40, "device", "独立 Mac"),
        Fact::object(4, Group, "海外服务器"),
        Fact::object(5, Group, "运维团队"),
        Fact::object(6, Concept, "服务器"),
        Fact::object(7, Concept, "月租资源"),
        Fact::link(1, 1, HasCopy, 2),
        Fact::link(2, 1, HasCopy, 3),
        Fact::link(3, 2, HostedOn, 21),
        Fact::link(4, 3, HostedOn, 21),
        Fact::link(5, 1, Relay, 30),
        Fact::link(6, 4, Member, 20),
        Fact::link(7, 4, Member, 21),
        Fact::link(8, 5, DefaultOwner, 4),
        Fact::link(9, 21, ConceptOf, 6),
        Fact::link(10, 21, ConceptOf, 7),
        Fact::link(11, 6, Related("可按月计费".into()), 7),
        Fact::Layer {
            object: 1,
            layer: "项目".into(),
        },
        Fact::Layer {
            object: 21,
            layer: "设备".into(),
        },
        Fact::Layer {
            object: 21,
            layer: "运维".into(),
        },
        Fact::Define {
            object: 7,
            field: "月费".into(),
            definition: Definition {
                meaning: "每月账单金额".into(),
                format: DataType::Number,
                unit: Some("JPY".into()),
                required: true,
            },
        },
        Fact::Wiki {
            object: 21,
            text: "同时承载预览和发布副本。".into(),
        },
    ]
}
fn write(k: &mut Kernel, c: &Context<'_>, facts: Vec<Fact>, source: &str) -> Outcome<Stamp> {
    k.apply(
        c,
        &Batch {
            at: k.stamp(c)?,
            evidence: source.into(),
            changes: facts.into_iter().map(Edit::Put).collect(),
        },
    )
}
fn names(a: &Answer) -> Vec<&str> {
    a.nodes.iter().map(|n| n.name.as_str()).collect()
}
fn reference(k: &Kernel, c: &Context<'_>, id: Id) -> Outcome<Reference> {
    Ok(Reference {
        at: k.stamp(c)?,
        id,
    })
}
fn demo(mut k: Kernel, path: &std::path::Path) -> Result<(), Box<dyn std::error::Error>> {
    use Kind::*;
    let c = task("assistant", "handover", 101);
    let overview = k.query(
        &c,
        Query::Overview {
            limit: 64,
            after: None,
        },
    )?;
    println!("首次接入    {}", names(&overview).join("、"));
    let root = overview.reference(1).unwrap();
    let query = Query::Explore {
        walk: Walk {
            root,
            steps: [HasCopy, HostedOn, ConceptOf]
                .into_iter()
                .map(|kind| Hop {
                    direction: Direction::Outgoing,
                    kind: Some(kind),
                })
                .collect(),
            repeat: false,
        },
        budget: Budget {
            scans: 32,
            output: 32,
        },
    };
    let a = k.query(&c, query.clone())?;
    println!(
        "从官网展开  {}，共查 {} 条关系",
        names(&a).join("、"),
        a.scanned
    );
    assert_eq!(a.nodes.len(), 6);
    let tokyo = a.reference(21).unwrap();
    let details = k.query(
        &c,
        Query::Details {
            object: tokyo.clone(),
            wiki: true,
        },
    )?;
    assert!(details.fields["月费"].value.is_none());
    println!(
        "东京机 21   {}，月费待核实",
        details.nodes[0].layers.join("、")
    );
    let owner = k.query(&c, Query::Owner { object: tokyo })?;
    assert_eq!(owner.decision, Some(Decision::Owner(5)));
    write(
        &mut k,
        &c,
        vec![Fact::link(12, 31, Owner, 21)],
        "用户明确移交",
    )?;
    assert!(matches!(k.query(&c, query), Err(Fault::Stale)));
    write(
        &mut k,
        &c,
        vec![
            Fact::object(22, Class::Entity("device".into()), "东京机 22"),
            Fact::link(13, 4, Member, 22),
        ],
        "新增设备登记",
    )?;
    let owners = k.query(
        &c,
        Query::MaintainedBy {
            owner: reference(&k, &c, 5)?,
            limit: 64,
        },
    )?;
    assert_eq!(
        owners.nodes.iter().map(|n| n.id).collect::<Vec<_>>(),
        [20, 22]
    );
    println!(
        "单机移交    21 由本人维护，团队仍负责{}",
        names(&owners).join("、")
    );
    let front = task("assistant", "q2", 104);
    let false_link = Fact::link(20, 1, Builds, 30);
    write(&mut k, &front, vec![false_link.clone()], "前台误判")?;
    k.receipt(
        &front,
        Receipt {
            request: "q2".into(),
            initiator: 31,
            relay: Some(30),
            executor: 21,
            observed: 103,
            inspected: vec![Key::Link(20)],
        },
    )?;
    k.observe(
        &Observation {
            record: Edit::Remove(false_link.key()),
            source: "香港服务登记".into(),
            observed: 105,
            until: 200,
        },
        106,
    )?;
    let back = task("reviewer", "q2", 106);
    k.reconcile(&back, &false_link.key())?.unwrap();
    let logs = k.journal(&back)?;
    println!(
        "任务复核    香港只承担中继，构建由东京执行。{} 次改图，{} 条轨迹",
        logs.operations.len(),
        logs.actions.len()
    );
    k.checkpoint()?;
    drop(k);
    let mut k = Kernel::open(path)?;
    let a = k.query(
        &c,
        Query::Owner {
            object: reference(&k, &c, 21)?,
        },
    )?;
    assert_eq!(a.decision, Some(Decision::Owner(31)));
    println!(
        "重开核对    版本 {}，{}，文件映射上限 {} MiB",
        a.at.revision,
        names(&a).join(" → "),
        k.mapping_limit().unwrap_or_default() >> 20
    );
    Ok(())
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let dir = tempfile::tempdir()?;
    let path = dir.path().join("demo.sqlite");
    let mut k = Kernel::open(&path)?;
    k.install(&policy("assistant"))?;
    k.install(&policy("reviewer"))?;
    write(&mut k, &task("assistant", "seed", 100), seed(), "合成登记")?;
    match std::env::args().nth(1).as_deref() {
        None | Some("demo") => demo(k, &path),
        Some("stdio") => {
            let c = task("assistant", "local", 101);
            let mut output = io::stdout().lock();
            let overview = json!({"read":{"op":"overview","limit":64}});
            writeln!(
                output,
                "{}",
                k.exchange(&c, overview.to_string().as_bytes())
            )?;
            output.flush()?;
            for line in io::stdin().lock().lines() {
                writeln!(output, "{}", k.exchange(&c, line?.as_bytes()))?;
                output.flush()?;
            }
            Ok(())
        }
        _ => Err("usage: cognition [demo|stdio]".into()),
    }
}
