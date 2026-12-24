//! Compare growing prefixes with native pages in an isolated workspace.
use clusterpilot_node::cognition::*;
use serde_json::{Value, json};
use std::time::Instant;

struct Case {
    shape: &'static str,
    root: Id,
    n: Id,
}

impl Case {
    fn build(&self, facts: &mut Vec<Fact>) -> Vec<Id> {
        let base = self.root;
        let object = |i, kind: &str| Fact::object(i, Class::Entity(kind.into()), format!("o{i}"));
        let mut gold = vec![];
        facts.push(object(
            base,
            if self.shape == "shared" {
                "project"
            } else {
                "database"
            },
        ));
        for i in 1..=self.n {
            let r = base + i;
            facts.push(object(r, "service"));
            let (source, target) = match self.shape {
                "chain" => (r - 1, r),
                "wide" => (r, base),
                "shared" => (base, r),
                _ => unreachable!(),
            };
            facts.push(Fact::link(r, source, Kind::Requires, target));
            gold.push(r);
        }
        if self.shape == "shared" {
            for i in 1..=self.n {
                for offset in [self.n, self.n * 2] {
                    let p = base + i + offset;
                    facts.push(object(p, "project"));
                    facts.push(Fact::link(p, p, Kind::Requires, base + i));
                    gold.push(p);
                }
            }
        }
        gold
    }

    fn measure(
        &self,
        k: &mut Kernel,
        ctx: &Context,
        gold: &[Id],
        strategy: &str,
        page: usize,
    ) -> Value {
        let object = Reference {
            at: k.stamp(ctx).unwrap(),
            id: self.root,
        };
        let mut ids = vec![];
        let mut nodes = vec![];
        let mut cursor = None;
        let (mut pages, mut scanned, mut us) = (0, 0, 0);
        let complete = loop {
            let output = match strategy {
                "prefix" => (ids.len() + page).min(512),
                "single" => 512,
                _ => page,
            };
            let budget = Budget {
                scans: 100_000,
                output,
            };
            let request = match cursor.take() {
                Some(cursor) => Query::Resume { cursor, budget },
                None => Query::Dependencies {
                    object: object.clone(),
                    shared: self.shape != "chain",
                    budget,
                },
            };
            let start = Instant::now();
            let a = k.query(ctx, request).unwrap();
            us += start.elapsed().as_micros() as u64;
            pages += 1;
            scanned += a.scanned;
            assert_eq!(a.at, object.at);
            let links: Vec<_> = a
                .facts
                .iter()
                .map(|doc| match doc.fact {
                    Fact::Link { id, .. } => id,
                    _ => unreachable!(),
                })
                .collect();
            let cards: Vec<_> = a.nodes.iter().map(|c| c.id).collect();
            if strategy == "prefix" {
                assert!(links.starts_with(&ids) && cards.starts_with(&nodes));
                ids = links;
                nodes = cards;
            } else {
                ids.extend(links);
                nodes.extend(cards);
            }
            if !a.truncated {
                break true;
            }
            if output == 512 && strategy != "native" {
                break false;
            }
            if strategy == "native" {
                cursor = Some(a.cursor.unwrap());
            }
            assert!(pages <= gold.len());
        };
        assert_eq!(ids, &gold[..ids.len()]);
        assert_eq!(nodes[0], self.root);
        assert_eq!(nodes[1..], ids);
        assert_eq!(complete, ids.len() == gold.len());
        if complete && strategy != "prefix" {
            let pivots = if self.shape == "shared" {
                self.n as usize
            } else {
                0
            };
            assert_eq!(scanned, gold.len() + pivots);
        }
        json!({"shape":self.shape,"expected":gold.len(),"strategy":strategy,"page":page,
            "complete":complete,"returned":ids.len(),"pages":pages,"scans":scanned,"us":us})
    }
}

fn main() {
    let cases = [
        Case {
            shape: "chain",
            root: 1,
            n: 32,
        },
        Case {
            shape: "chain",
            root: 100,
            n: 128,
        },
        Case {
            shape: "wide",
            root: 500,
            n: 512,
        },
        Case {
            shape: "shared",
            root: 2000,
            n: 120,
        },
        Case {
            shape: "chain",
            root: 3000,
            n: 4096,
        },
    ];
    let scratch = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("scratch");
    std::fs::create_dir_all(&scratch).unwrap();
    let work = tempfile::tempdir_in(scratch).unwrap();
    let db = work.path().join("bench.sqlite");
    let mut k = Kernel::open(&db).unwrap();
    let ctx = Context {
        subject: "local",
        task: "measure",
        now: 10,
    };
    k.install(&Policy {
        subject: ctx.subject.into(),
        version: 1,
        issued: 1,
        until: 100,
        objects: None,
        relations: None,
        fields: None,
        wiki: false,
        evidence: false,
        write: true,
        editable: None,
        audit: false,
        confirm: true,
    })
    .unwrap();
    let mut facts = vec![];
    let expected: Vec<_> = cases.iter().map(|case| case.build(&mut facts)).collect();
    k.apply(
        &ctx,
        &Batch {
            at: k.stamp(&ctx).unwrap(),
            evidence: "isolated".into(),
            changes: facts.into_iter().map(Edit::Put).collect(),
        },
    )
    .unwrap();
    let mut rows = vec![];
    for index in ["memory", "mapped"] {
        if index == "mapped" {
            k.checkpoint().unwrap();
            drop(k);
            k = Kernel::open(&db).unwrap();
            assert!(k.mapping_limit().is_some());
        }
        for (case, gold) in cases.iter().zip(&expected) {
            let mut plans = vec![
                ("single", 512),
                ("native", 2),
                ("native", 8),
                ("native", 32),
                ("prefix", 8),
            ];
            if gold.len() <= 512 {
                plans.push(("prefix", 2));
            }
            case.measure(&mut k, &ctx, gold, "native", 32);
            for round in 0..5 {
                plans.rotate_left(1);
                for (strategy, page) in &plans {
                    let mut row = case.measure(&mut k, &ctx, gold, strategy, *page);
                    row["index"] = json!(index);
                    row["round"] = json!(round);
                    rows.push(row);
                }
            }
        }
    }
    println!("{}", serde_json::to_string_pretty(&rows).unwrap());
}
