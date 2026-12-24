//! Synthetic registry. No relationship is inferred from a coordinate or q2.
use super::*;
use serde_json::json;

fn asset(id: Id, kind: &str, name: &str) -> Asset {
    Asset {
        id,
        kind: kind.into(),
        name: name.into(),
        collections: vec![],
        categories: None,
        properties: vec![],
    }
}
fn reading(field: &str, unit: &str, meaning: &str, value: Option<usize>) -> Property {
    Property {
        field: field.into(),
        value: value.map(|n| json!(n)),
        definition: Definition {
            meaning: meaning.into(),
            format: DataType::Number,
            unit: Some(unit.into()),
            required: true,
        },
    }
}
pub fn sample() -> Inventory {
    let mut assets = vec![
        asset(1, "project", "工作室官网"),
        asset(2, "replica", "预览副本"),
        asset(3, "replica", "发布副本"),
        asset(10, "service", "页面服务"),
        asset(11, "database", "内容库"),
        asset(30, "device", "香港中继"),
        asset(31, "person", "本人"),
        asset(40, "device", "独立 Mac"),
    ];
    for (index, name) in [
        "东京机 21",
        "东京机 22",
        "首尔机 01",
        "伦敦机 02",
        "新加坡机 03",
    ]
    .iter()
    .enumerate()
    {
        let mut a = asset(21 + index as Id, "device", name);
        a.collections.push("海外服务器".into());
        a.properties.push(reading(
            "月费",
            "JPY",
            "核对长期租用设备的月度账单",
            (index != 0).then_some(1500 + index * 100),
        ));
        a.properties.push(reading(
            "物理内存",
            "GiB",
            "服务器可安装的物理内存总量",
            Some([64, 128, 32, 64, 64][index]),
        ));
        assets.push(a);
    }
    Inventory {
        source: "隔离项目登记".into(),
        sequence: 1,
        observed: 98,
        until: 1000,
        assets,
        links: vec![
            Fact::link(1, 1, Kind::HasCopy, 2),
            Fact::link(2, 1, Kind::HasCopy, 3),
            Fact::link(3, 2, Kind::HostedOn, 21),
            Fact::link(4, 3, Kind::HostedOn, 21),
            Fact::link(5, 1, Kind::Requires, 10),
            Fact::link(6, 10, Kind::Requires, 11),
            Fact::link(7, 11, Kind::HostedOn, 21),
            Fact::link(8, 10, Kind::HostedOn, 21),
        ],
    }
}

pub fn create(k: &mut Kernel) -> Outcome<Value> {
    for actor in ["registry", "editor", "reviewer", "viewer"] {
        k.install(&policy(actor))?;
    }
    let catalog = ctx("registry", "discovery", 100);
    let mut inventory = sample();
    for a in &mut inventory.assets {
        if (21..=25).contains(&a.id) {
            a.categories = Some(vec!["月租资源".into(), "服务器".into()]);
        }
    }
    let discovered = k.discover(&catalog, &inventory)?;
    // A local approved glossary, deliberately distinct from model inference.
    let choices = k.govern(
        &ctx("reviewer", "curation", 101),
        Limits::default(),
        || 101,
        &mut |b: &Brief| {
            Ok(Advice::Define {
                name: match b.topic.field.as_str() {
                    "月费" => "月租资源",
                    "物理内存" => "服务器",
                    _ => return Err(Fault::Conflict),
                }
                .into(),
                reason: "沿用工作室给定的分类口径".into(),
                check: "未拿到账单的设备不填零".into(),
            })
        },
    )?;
    let overseas = k
        .query(
            &catalog,
            Query::Search {
                term: "海外服务器".into(),
                limit: 1,
                after: None,
            },
        )?
        .nodes[0]
        .id;
    let mut facts = vec![
        Fact::object(5, Class::Group, "运维团队"),
        Fact::Layer {
            object: 5,
            layer: "organization".into(),
        },
        Fact::link(9, 5, Kind::DefaultOwner, overseas),
        Fact::Wiki {
            object: 21,
            text: "同机保存官网预览和发布副本。两份代码必须分别核对。".into(),
        },
    ];
    let mut cases = case_facts();
    let discovery: Vec<_> = cases
        .iter()
        .filter_map(|f| match f {
            Fact::Object { id, .. } => Some(*id),
            _ => None,
        })
        .collect();
    facts.append(&mut cases);
    studio_network(&mut facts);
    if let [first, second] = choices.outcomes.as_slice()
        && let (Some(a), Some(b)) = (first.concept, second.concept)
    {
        // Meaning comes from a workshop convention, not inferred co-occurrence.
        facts.push(Fact::link(
            10,
            a,
            Kind::Related("可共同用于成本核算".into()),
            b,
        ));
    }
    k.apply(
        &catalog,
        &Batch {
            at: k.stamp(&catalog)?,
            evidence: "工作室分工、计费口径与财务项目登记".into(),
            changes: facts.into_iter().map(Edit::Put).collect(),
        },
    )?;
    let front = ctx("editor", "q2", 104);
    let wrong = Fact::link(20, 1, Kind::Builds, 30);
    k.apply(
        &front,
        &Batch {
            at: k.stamp(&front)?,
            evidence: "误记为构建方".into(),
            changes: vec![Edit::Put(wrong.clone())],
        },
    )?;
    k.receipt(
        &front,
        Receipt {
            request: "q2".into(),
            initiator: 40,
            relay: Some(30),
            executor: 21,
            observed: 103,
            inspected: vec![wrong.key()],
        },
    )?;
    k.observe(
        &Observation {
            record: Edit::Remove(wrong.key()),
            source: "独立构建服务登记".into(),
            observed: 105,
            until: 200,
        },
        106,
    )?;
    let review = k.finish_task(&ctx("reviewer", "q2", 106))?;
    let p = Projection {
        focus: Reference {
            at: k.stamp(&catalog)?,
            id: 21,
        },
        depth: 4,
        folded: [overseas].into(),
        budget: Budget {
            scans: 128,
            output: 128,
        },
    };
    let scene = k.project(&catalog, &p)?;
    assert!(scene.view.nodes.iter().any(|c| c.class == Class::Concept));
    assert_eq!(review.corrected, [Key::Link(20)]);
    Ok(
        json!({"registered":discovered.applied,"definitions":choices.outcomes,
        "levels":scene.levels.len(),"visible":scene.view.nodes.len(),"corrected":review.corrected,
        "discovery":discovery,"group":overseas,"revision":scene.view.at.revision,"studio":105,
        "examples":[
            {"kind":"impact","root":21,"text":"东京机 21 停机会影响谁？"},
            {"kind":"dependencies","root":51,"text":"财务对账用哪些机器？"},
            {"kind":"shared","root":53,"text":"哪些业务共用订单库？"},
            {"kind":"route","root":1,"target":21,"direction":"outgoing","text":"官网和东京机 21 如何相连？"}
        ]}),
    )
}

fn add(out: &mut Vec<Fact>, id: Id, kind: &str, name: impl Into<String>) {
    let level = match kind {
        "project" => "projects",
        "device" => "hardware",
        "database" | "replica" => "data",
        _ => "services",
    };
    out.push(Fact::object(id, Class::Entity(kind.into()), name));
    out.push(Fact::Layer {
        object: id,
        layer: level.into(),
    });
}

// Keep the named examples identical in the import, test and large workspace.
fn case_facts() -> Vec<Fact> {
    use Kind::*;
    let mut facts = vec![];
    for (id, kind, name, layer) in [
        (51, "project", "财务对账", "projects"),
        (52, "project", "商城下单", "projects"),
        (53, "database", "订单库", "data"),
        (54, "service", "对账服务", "services"),
        (55, "device", "东京数据库主机", "hardware"),
        (56, "device", "香港业务主机", "hardware"),
    ] {
        facts.push(Fact::object(id, Class::Entity(kind.into()), name));
        facts.push(Fact::Layer {
            object: id,
            layer: layer.into(),
        });
    }
    facts.extend([
        Fact::link(51, 51, Kind::Requires, 53),
        Fact::link(52, 52, Kind::Requires, 53),
        Fact::link(53, 51, Kind::Requires, 54),
        Fact::link(54, 53, Kind::HostedOn, 55),
        Fact::link(55, 54, Kind::HostedOn, 56),
    ]);
    let mut rel = 1000;
    for (id, kind, name) in [
        (100, "project", "云端影棚"),
        (101, "project", "客户审片"),
        (102, "service", "素材同步"),
        (103, "service", "渲染服务"),
        (104, "service", "审片网关"),
        (105, "database", "素材库"),
        (106, "database", "镜头索引"),
        (107, "replica", "审片副本"),
        (108, "device", "素材主机"),
        (109, "device", "渲染机 A"),
        (110, "device", "渲染机 B"),
        (111, "device", "审片主机"),
    ] {
        add(&mut facts, id, kind, name);
    }
    for (source, kind, target) in [
        (100, Requires, 102),
        (100, Requires, 103),
        (100, Requires, 105),
        (101, Requires, 104),
        (101, HasCopy, 107),
        (101, Requires, 105),
        (102, Requires, 105),
        (102, HostedOn, 108),
        (103, Requires, 105),
        (103, Requires, 106),
        (103, HostedOn, 109),
        (103, HostedOn, 110),
        (104, Requires, 106),
        (104, HostedOn, 111),
        (105, HostedOn, 108),
        (106, HostedOn, 110),
        (107, HostedOn, 111),
        (107, Requires, 105),
    ] {
        facts.push(Fact::link(rel, source, kind, target));
        rel += 1;
    }
    facts
}

pub fn pattern_sample() -> Inventory {
    let mut inv = Inventory {
        source: "工作室业务登记".into(),
        sequence: 1,
        observed: 98,
        until: 1000,
        assets: vec![],
        links: vec![],
    };
    for fact in case_facts() {
        match fact {
            Fact::Object {
                id,
                class: Class::Entity(kind),
                name,
                ..
            } => inv.assets.push(asset(id, &kind, &name)),
            Fact::Link { .. } => inv.links.push(fact),
            _ => (),
        }
    }
    inv
}

// Extra synthetic projects exercise spatial navigation only in "serve" and
// "demo". They share no identity or dependency with the handoff fixtures.
fn studio_network(facts: &mut Vec<Fact>) {
    use Kind::*;
    let mut rel = 1018;
    let mut link = |out: &mut Vec<Fact>, source, kind, target| {
        out.push(Fact::link(rel, source, kind, target));
        rel += 1;
    };
    let names = [
        "发布平台",
        "数据分析",
        "音频工坊",
        "素材分发",
        "在线课堂",
        "内容审核",
        "客户协作",
        "资源归档",
    ];
    let jobs = [
        "编排", "采集", "同步", "存储", "缓存", "预览", "索引", "转码", "归档", "校验", "检索",
        "分发",
    ];
    for (i, name) in names.iter().enumerate() {
        let project = 1000 + 200 * i as u32;
        add(facts, project, "project", *name);
        // The projects share some services, but differ in size and shape.
        let count = [7, 10, 11, 12, 9, 11, 12, 12][i];
        for (j, job) in jobs.iter().enumerate().take(count) {
            let service = project + 1 + 15 * j as u32;
            let prefix = format!("{name} · {job}");
            add(facts, service, "service", &prefix);
            add(facts, service + 1, "device", format!("{prefix}主机"));
            add(facts, service + 2, "database", format!("{prefix}库"));
            let gateway = match (i, j) {
                (1 | 5, 3..) => project + 1 + (j % 3) as u32 * 15,
                (3, 1..) if j % 4 != 0 => service - 15,
                (6, 4..) => project + 1,
                _ => project,
            };
            link(facts, gateway, Requires, service);
            link(facts, service, HostedOn, service + 1);
            link(facts, service, Requires, service + 2);
            link(facts, service + 2, HostedOn, service + 1);
            if gateway != service - 15 && j > 0 && j % 3 == 0 {
                link(facts, service, Requires, service - 15)
            }
            if j > 0 && (i + j) % 3 != 0 {
                link(facts, service, Requires, project + 3);
            }
            for w in 0..(5 + (i * 3 + j * 5) % 7) as u32 {
                let instance = service + 3 + w;
                add(
                    facts,
                    instance,
                    "service",
                    format!("{prefix}任务 {:02}", w + 1),
                );
                let upstream = if w > 0 && (i + j + w as usize) % 3 == 0 {
                    instance - 1
                } else {
                    service
                };
                link(facts, upstream, Requires, instance);
                link(
                    facts,
                    instance,
                    if w % 3 == 1 { Requires } else { HostedOn },
                    service + if w % 3 == 1 { 2 } else { 1 },
                );
            }
        }
    }
    for (a, b) in [
        (104, 1001),
        (1001, 1201),
        (1216, 1401),
        (1416, 1601),
        (1616, 1801),
        (1801, 2001),
        (2016, 2201),
        (2201, 2401),
        (2416, 1001),
        (1801, 1201),
        (1616, 2201),
        (1016, 1618),
        (1031, 2218),
        (1246, 2018),
        (1421, 1621),
        (1431, 2018),
        (1631, 2418),
        (1651, 2218),
        (1846, 2046),
        (2016, 1433),
        (2201, 1218),
        (2446, 1461),
    ] {
        link(facts, a, Related("协作".into()), b);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Instant;

    #[test]
    fn studio_patterns_follow_only_changed_dependencies() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("cases.sqlite");
        let mut k = Kernel::open(&path).unwrap();
        let mut writer = policy("registry");
        writer.confirm = true;
        k.install(&writer).unwrap();
        k.install(&policy("viewer")).unwrap();
        let read = ctx("viewer", "inspect", 110);
        let write = ctx("registry", "test", 105);
        let mut inventory = pattern_sample();
        let centers = inventory.assets.iter().map(|a| a.id).collect::<Vec<_>>();
        assert_eq!((centers.len(), inventory.links.len()), (18, 23));
        let query = |k: &mut Kernel| {
            let at = k.stamp(&read).unwrap();
            let started = Instant::now();
            let r = k
                .patterns(
                    &read,
                    &PatternRequest {
                        at: at.clone(),
                        centers: centers.clone(),
                        budget: Budget {
                            scans: 512,
                            output: 64,
                        },
                    },
                )
                .unwrap();
            println!(
                "revision {} · scanned {} · reused {} · refreshed {} · links {} · {:?}",
                at.revision,
                r.scanned,
                r.reused_scans,
                r.refreshed,
                r.output,
                started.elapsed()
            );
            assert_eq!(k.stamp(&read).unwrap(), at);
            assert!(!r.sampled && r.incomplete.is_empty());
            r
        };
        let links = std::mem::take(&mut inventory.links);
        inventory.links = links
            .iter()
            .filter(|f| {
                matches!(
                    f,
                    Fact::Link {
                        id: 51 | 52 | 1002 | 1005,
                        ..
                    }
                )
            })
            .cloned()
            .collect();
        k.discover(&write, &inventory).unwrap();
        let initial = query(&mut k);
        assert_eq!(
            (initial.scanned, initial.output, initial.patterns.len()),
            (8, 4, 1)
        );
        let project = &initial.patterns[0];
        assert_eq!(
            project.shape,
            Shape {
                center: "database".into(),
                direction: Direction::Incoming,
                kind: Kind::Requires,
                neighbor: "project".into()
            }
        );
        let ids = |p: &Pattern| {
            p.examples
                .iter()
                .map(|e| {
                    (
                        e.center.id,
                        e.neighbors
                            .iter()
                            .map(|w| (w.node.id, w.relation))
                            .collect::<Vec<_>>(),
                    )
                })
                .collect::<Vec<_>>()
        };
        assert_eq!(
            ids(project),
            [
                (53, vec![(51, 51), (52, 52)]),
                (105, vec![(100, 1002), (101, 1005)])
            ]
        );
        inventory.links = links;
        inventory.sequence += 1;
        inventory.observed += 1;
        k.discover(&write, &inventory).unwrap();
        k.checkpoint().unwrap();
        drop(k);
        let mut k = Kernel::open(&path).unwrap();
        let all = query(&mut k);
        assert_eq!((all.scanned, all.output, all.patterns.len()), (46, 8, 2));
        assert_eq!(all.patterns[0], *project);
        assert_eq!(
            ids(&all.patterns[1]),
            [
                (105, vec![(102, 1006), (103, 1008)]),
                (106, vec![(103, 1009), (104, 1012)])
            ]
        );
        assert_eq!(query(&mut k).refreshed, 0);
        let remove = Batch {
            at: k.stamp(&write).unwrap(),
            evidence: "合成依赖变更".into(),
            changes: vec![Edit::Remove(Key::Link(1005))],
        };
        assert!(matches!(k.apply(&write, &remove), Err(Fault::Confirmation)));
        assert_eq!(query(&mut k).refreshed, 0);
        k.confirm(&write, &remove).unwrap();
        let partial = query(&mut k);
        assert_eq!(
            (partial.refreshed, partial.scanned + partial.reused_scans),
            (2, 44)
        );
        assert_eq!(partial.patterns, all.patterns[1..]);
        let fresh = query(&mut Kernel::open(&path).unwrap());
        assert_eq!(partial.patterns, fresh.patterns);
        k.apply(
            &write,
            &Batch {
                at: k.stamp(&write).unwrap(),
                evidence: "恢复合成登记".into(),
                changes: vec![Edit::Put(Fact::link(1005, 101, Kind::Requires, 105))],
            },
        )
        .unwrap();
        let restored = query(&mut k);
        assert_eq!(restored.refreshed, 2);
        assert_eq!(restored.patterns, all.patterns);
        assert_eq!(
            restored.patterns,
            query(&mut Kernel::open(&path).unwrap()).patterns
        );
    }
}
