//! Compile the small vocabulary supplied by the host. A phrase (entity)
//! belongs to a concept, which denotes one or more field concepts. Walk back
//! to the concrete fields. No question, object names or domain values here.
use oh_my_brain::cognition::*;
use std::collections::{BTreeMap, BTreeSet};
use std::io;

type Terms = BTreeMap<String, BTreeSet<String>>;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let terms: Terms = serde_json::from_reader(io::stdin().lock())?;
    let fields = terms.values().flatten().collect::<BTreeSet<_>>();
    let mut k = Kernel::open(":memory:")?;
    for subject in ["vocabulary", "assistant"] {
        let mut p = Policy::reader(subject, 1, 1, 90, []);
        p.objects = None;
        p.relations = None;
        p.write = subject == "vocabulary";
        k.install(&p)?;
    }
    let c = Context {
        subject: "vocabulary",
        task: "register",
        now: 10,
    };
    let mut objects = Vec::new();
    let mut links = Vec::new();
    let mut roots = BTreeMap::new();
    let mut codes = BTreeMap::new();
    let mut connect = |a, kind, b| {
        links.push(Fact::link(links.len() as Id + 1, a, kind, b));
    };
    for &field in &fields {
        let id = objects.len() as Id + 1;
        objects.push(Fact::object(id, Class::Entity("field".into()), field));
        objects.push(Fact::object(
            id + 1,
            Class::Concept,
            format!("property {field}"),
        ));
        connect(id, Kind::ConceptOf, id + 1);
        codes.insert(field, id + 1);
    }
    for (term, choices) in &terms {
        let id = objects.len() as Id + 1;
        objects.push(Fact::object(id, Class::Entity("phrase".into()), term));
        objects.push(Fact::object(
            id + 1,
            Class::Concept,
            format!("sense {term}"),
        ));
        connect(id, Kind::ConceptOf, id + 1);
        for field in choices {
            connect(id + 1, Kind::Related("denotes".into()), codes[field]);
        }
        roots.insert(term, id);
    }
    k.apply(
        &c,
        &Batch {
            at: k.stamp(&c)?,
            evidence: "host-vocabulary".into(),
            changes: objects.into_iter().chain(links).map(Edit::Put).collect(),
        },
    )?;
    let reader = Context {
        subject: "assistant",
        task: "compile",
        now: 11,
    };
    let at = k.stamp(&reader)?;
    let mut out = Terms::new();
    for (term, id) in roots {
        let steps = [
            (Direction::Outgoing, Kind::ConceptOf),
            (Direction::Outgoing, Kind::Related("denotes".into())),
            (Direction::Incoming, Kind::ConceptOf),
        ]
        .into_iter()
        .map(|(direction, kind)| Hop {
            direction,
            kind: Some(kind),
        })
        .collect();
        let q = Query::Explore {
            walk: Walk {
                root: Reference { at: at.clone(), id },
                steps,
                repeat: false,
            },
            budget: Budget {
                scans: 128,
                output: 128,
            },
        };
        // The glossary is a registration. Do not fabricate independent evidence.
        let r = k.query_current(&reader, q, LinkPolicy::WhenObserved)?;
        assert!(!r.answer.truncated);
        assert_eq!(r.evidence.registered, r.answer.facts.len());
        let keys = r
            .answer
            .nodes
            .into_iter()
            .filter(|n| matches!(&n.class,Class::Entity(kind) if kind=="field"))
            .map(|n| n.name)
            .collect();
        out.insert(term.clone(), keys);
    }
    assert_eq!(out, terms);
    serde_json::to_writer(io::stdout().lock(), &out)?;
    Ok(())
}
