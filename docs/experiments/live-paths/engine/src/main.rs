//! This adapter accepts only opaque identity numbers, predicate IDs and roots.
//! It cannot see questions, reference paths or answers. No live executor.
mod upkeep;
use oh_my_brain::cognition::*;
use serde::{Deserialize, Serialize};
use std::{
    collections::{BTreeMap, HashMap, HashSet, VecDeque},
    io,
    time::Instant,
};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Input {
    nodes: Id,
    edges: Vec<[Id; 4]>, // positive serial, subject, single-valued predicate, object
    roots: Vec<Id>,
}

#[derive(Serialize, Default)]
struct WalkResult {
    paths: Vec<[Id; 2]>,
    calls: usize,
    scans: usize,
    blocked: usize,
    confirmed: usize,
    micros: u128,
}

fn init(input: &Input) -> Outcome<Kernel> {
    let mut k = Kernel::open(":memory:")?;
    let mut curator = Policy::reader("importer", 1, 1, 900, []);
    curator.objects = None;
    curator.relations = None;
    curator.write = true;
    k.install(&curator)?;
    let mut reader = Policy::reader("reader", 1, 1, 900, []);
    reader.objects = None;
    reader.relations = None;
    k.install(&reader)?;
    let c = Context {
        subject: "importer",
        task: "seed",
        now: 10,
    };
    let mut last = BTreeMap::new();
    let mut facts = (1..=input.nodes)
        .map(|id| Fact::object(id, Class::Entity("entry".into()), format!("object-{id}")))
        .collect::<Vec<_>>();
    for &[id, a, p, b] in &input.edges {
        let winner = last.entry((a, p)).or_insert(id);
        *winner = (*winner).max(id);
        facts.push(Fact::link(id, a, Kind::Related(format!("field-{p}")), b));
    }
    k.apply(
        &c,
        &Batch {
            at: k.stamp(&c)?,
            evidence: "import".into(),
            changes: facts.iter().cloned().map(Edit::Put).collect(),
        },
    )?;
    // The host projects this source's single-value update rule into observations.
    // This simulates the interface, not independent real-world corroboration.
    for (&[id, a, p, _], fact) in input.edges.iter().zip(&facts[input.nodes as usize..]) {
        let latest = last[&(a, p)];
        let record = if id == latest {
            Edit::Put(fact.clone())
        } else {
            Edit::Remove(Key::Link(id))
        };
        assert!(k.observe_versioned(
            &Observation {
                record,
                source: "projection".into(),
                observed: 11,
                until: 200
            },
            11,
            i64::from(latest)
        )?);
    }
    Ok(k)
}

fn explore(
    k: &mut Kernel,
    c: &Context<'_>,
    root: Id,
    policy: Option<LinkPolicy>,
    single: bool,
) -> Outcome<WalkResult> {
    let clock = Instant::now();
    let stamp = k.stamp(c)?;
    let mut out = WalkResult::default();
    let mut known = HashMap::from([(root, 0u32)]);
    let mut emitted = HashSet::new();
    let mut queue = VecDeque::from([root]);
    let budget = Budget {
        scans: 256,
        output: 128,
    };
    let step = Hop {
        direction: Direction::Outgoing,
        kind: None,
    };
    while let Some(id) = queue.pop_front() {
        let mut request = Query::Explore {
            walk: Walk {
                root: Reference {
                    at: stamp.clone(),
                    id,
                },
                steps: vec![step.clone(); if single { 1 } else { 4 }],
                repeat: false,
            },
            budget,
        };
        loop {
            let a = if let Some(p) = policy {
                let r = k.query_current(c, request, p)?;
                assert_eq!(r.evidence.registered, 0);
                assert_eq!(r.evidence.confirmed, r.answer.facts.len());
                assert_eq!(r.evidence.confirmed + r.evidence.blocked, r.answer.scanned);
                out.blocked += r.evidence.blocked;
                out.confirmed += r.evidence.confirmed;
                r.answer
            } else {
                k.query(c, request)?
            };
            assert_eq!(a.at, stamp);
            out.calls += 1;
            out.scans += a.scanned;
            for d in a.facts {
                let Fact::Link {
                    id, source, target, ..
                } = d.fact
                else {
                    panic!("only links")
                };
                let depth = known[&source] + 1;
                if emitted.insert(id) {
                    assert!(depth <= 4);
                    out.paths.push([depth, id - 1]);
                    if let std::collections::hash_map::Entry::Vacant(e) = known.entry(target) {
                        e.insert(depth);
                        if single && depth < 4 {
                            queue.push_back(target);
                        }
                    }
                }
            }
            if !a.truncated {
                break;
            }
            request = Query::Resume {
                cursor: a.cursor.expect("continuation"),
                budget,
            };
        }
    }
    out.paths.sort_unstable();
    out.micros = clock.elapsed().as_micros();
    Ok(out)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let input: Input = serde_json::from_reader(io::stdin().lock())?;
    if let Some(flag) = std::env::args().nth(1) {
        assert!(matches!(flag.as_str(), "--upkeep" | "--batches"));
        serde_json::to_writer(
            io::stdout().lock(),
            &upkeep::study(&input, flag == "--batches")?,
        )?;
        return Ok(());
    }
    let mut k = init(&input)?;
    let mut rows = Vec::new();
    for (i, &root) in input.roots.iter().enumerate() {
        let task = format!("request-{i}");
        let c = Context {
            subject: "reader",
            task: &task,
            now: 12,
        };
        let mut row = BTreeMap::new();
        // Rotate the order so the same arm does not always warm the cache.
        let mut variants = [
            ("registered", None, false),
            ("checked", Some(LinkPolicy::WhenObserved), false),
            ("strict", Some(LinkPolicy::RequireObserved), false),
            ("step", Some(LinkPolicy::RequireObserved), true),
        ];
        variants.rotate_left(i % 4);
        for (name, policy, single) in variants {
            row.insert(name, explore(&mut k, &c, root, policy, single)?);
        }
        assert_eq!(row["checked"].paths, row["strict"].paths);
        assert_eq!(row["step"].paths, row["strict"].paths);
        rows.push(row);
    }
    serde_json::to_writer(io::stdout().lock(), &rows)?;
    Ok(())
}
