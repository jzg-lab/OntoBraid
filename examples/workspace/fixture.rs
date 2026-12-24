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

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Instant;

    #[test]
    fn patterns_follow_only_changed_dependencies() {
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
