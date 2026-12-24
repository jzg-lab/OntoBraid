use super::*;
use Kind::*;

fn start(k: &Kernel, ctx: &Context<'_>, id: Id, shared: bool, budget: Budget) -> Query {
    Query::Dependencies {
        object: reference(k, ctx, id),
        budget,
        shared,
    }
}

const ONE: Budget = Budget {
    scans: 1,
    output: 1,
};

fn compare(k: &mut Kernel, c: &Context<'_>, id: Id, shared: bool, page: Budget) -> Answer {
    let whole = start(
        k,
        c,
        id,
        shared,
        Budget {
            scans: 3000,
            output: 512,
        },
    );
    let expected = k.query(c, whole).unwrap();
    assert!(!expected.truncated && expected.cursor.is_none());
    let mut query = start(k, c, id, shared, page);
    let mut nodes = vec![];
    let mut facts = vec![];
    let mut scans = 0;
    let mut until = i64::MAX;
    loop {
        let a = k.query(c, query).unwrap();
        assert_eq!(a.at, expected.at);
        assert!(a.until <= until);
        until = a.until;
        assert!(a.scanned <= page.scans && a.facts.len() <= page.output);
        assert_eq!(a.truncated, a.cursor.is_some());
        nodes.extend(a.nodes);
        facts.extend(a.facts);
        scans += a.scanned;
        assert!(scans <= expected.scanned);
        let Some(cursor) = a.cursor else { break };
        assert!(a.scanned > 0);
        query = Query::Resume {
            cursor,
            budget: page,
        };
    }
    assert_eq!(nodes, expected.nodes);
    assert_eq!(json!(facts), json!(expected.facts));
    assert_eq!((scans, until), (expected.scanned, expected.until));
    expected
}

#[test]
fn paged_project_reverses_once_preserving_all_pivots_cycles_and_parallel_links() {
    let mut k = setup(":memory:");
    let c = context("pivots");
    put(
        &mut k,
        &c,
        vec![
            from(40, "database"),
            from(41, "project"),
            from(42, "service"),
            Fact::link(51, 1, Requires, 40),
            Fact::link(52, 1, Requires, 40),
            Fact::link(53, 41, Requires, 40),
            Fact::link(54, 41, Requires, 42),
            Fact::link(55, 40, Requires, 2),
            Fact::link(56, 2, Requires, 40),
            Fact::link(57, 40, HostedOn, 21),
        ],
    )
    .unwrap();
    for budget in [
        ONE,
        Budget {
            scans: 4,
            output: 1,
        },
        Budget {
            scans: 2,
            output: 8,
        },
    ] {
        let a = compare(&mut k, &c, 1, true, budget);
        assert_eq!(ids(&a), [1, 40, 2, 3, 21, 41]);
        assert_eq!((a.facts.len(), a.scanned), (10, 19));
        let b = compare(&mut k, &c, 1, false, budget);
        assert_eq!(ids(&b), [1, 40, 2, 3, 21]);
        let d = compare(&mut k, &c, 40, true, budget);
        assert_eq!(ids(&d), [40, 1, 2, 41]);
    }
    let impact = k
        .query(
            &c,
            Query::Impact {
                object: reference(&k, &c, 40),
                budget: ONE,
            },
        )
        .unwrap();
    assert!(impact.truncated && impact.cursor.is_none());
    assert_eq!(impact.coverage_complete, Some(false));
}

#[test]
fn long_chain_and_wide_row_survive_filtered_windows_and_mapped_reopen() {
    let tmp = tempfile::tempdir().unwrap();
    let path = tmp.path().join("pages.sqlite");
    let mut k = setup(&path);
    let c = context("windows");
    let mut facts = vec![];
    for i in 100..500 {
        facts.push(from(i, "service"));
        facts.push(Fact::Link {
            id: i,
            source: 20,
            target: i,
            kind: Requires,
            until: (i % 3 == 0).then_some(110),
        });
        if i > 100 {
            facts.push(Fact::link(i + 500, i - 1, Requires, i));
        }
    }
    put(&mut k, &c, facts).unwrap();
    let mut p = Policy::reader("observer", 1, 1, 1000, [20, 101, 102, 350, 401, 402, 499]);
    p.relations = Some((100..500).filter(|&id| id != 350).collect());
    k.install(&p).unwrap();
    let reader = Context {
        subject: "observer",
        now: 110,
        ..c
    };
    for mapped in [false, true] {
        if mapped {
            k.checkpoint().unwrap();
            drop(k);
            k = Kernel::open(&path).unwrap();
            assert!(k.mapping_limit().is_some());
        }
        let answer = compare(&mut k, &reader, 20, false, ONE);
        assert_eq!(ids(&answer), [20, 101, 401, 499]);
        assert_eq!(answer.scanned, 3);
        assert!(answer.facts.iter().all(|f| f.evidence.is_none()));
        let deep = compare(
            &mut k,
            &c,
            100,
            false,
            Budget {
                scans: 7,
                output: 9,
            },
        );
        assert_eq!(ids(&deep), (100..500).collect::<Vec<_>>());
    }
}

#[test]
fn dense_shared_pages_emit_each_relation_once_even_when_reverse_pages_are_empty() {
    let mut k = setup(":memory:");
    let c = context("dense");
    let mut facts: Vec<_> = (100..132).map(|id| from(id, "service")).collect();
    facts.extend((200..208).map(|id| from(id, "project")));
    facts.push(from(75, "project"));
    let mut link = 1000;
    for target in 100..132 {
        for source in std::iter::once(75).chain(100..132).chain(200..208) {
            facts.push(Fact::link(link, source, Requires, target));
            link += 1;
        }
    }
    put(&mut k, &c, facts).unwrap();
    let budget = Budget {
        scans: 11,
        output: 7,
    };
    let mut query = start(&k, &c, 75, true, budget);
    let mut relations = std::collections::BTreeSet::new();
    let (mut count, mut scans, mut empty) = (0, 0, false);
    loop {
        let Reply::Mapped { view, .. } = k.dispatch(&c, Request::Map(query)).unwrap() else {
            panic!("expected a mapped page")
        };
        count += view.nodes.len();
        scans += view.scanned;
        empty |= view.facts.is_empty() && view.truncated;
        for doc in view.facts {
            let Fact::Link { id, .. } = doc.fact else {
                panic!("expected a link")
            };
            assert!(relations.insert(id));
        }
        let Some(cursor) = view.cursor else { break };
        query = Query::Resume { cursor, budget };
    }
    assert!(empty);
    assert_eq!(count, 1 + 32 + 8);
    assert_eq!(scans, (33 + 41) * 32);
    assert_eq!(relations, (1000..link).collect());
    let usage = k.concept_usage(&c, c.subject, &[c.task.into()]).unwrap();
    assert_eq!(usage.questions, 1);
    assert!(usage.unknown.is_empty());
}

#[test]
fn dependency_pages_bind_authority_time_task_and_revision() {
    let mut k = setup(":memory:");
    let c = context("expiry");
    put(
        &mut k,
        &c,
        vec![Fact::Link {
            id: 31,
            source: 1,
            target: 20,
            kind: Requires,
            until: Some(110),
        }],
    )
    .unwrap();
    k.install(&host("other")).unwrap();
    let begin = |k: &mut Kernel| {
        let a = k.query(&c, start(k, &c, 1, true, ONE)).unwrap();
        assert_eq!(a.until, 110);
        Query::Resume {
            cursor: a.cursor.unwrap(),
            budget: ONE,
        }
    };
    let first = begin(&mut k);
    for invalid in [
        context("other-task"),
        Context {
            subject: "other",
            ..c
        },
    ] {
        assert!(matches!(
            k.query(&invalid, first.clone()),
            Err(Fault::Stale)
        ));
    }
    let second = k.query(&Context { now: 105, ..c }, first.clone()).unwrap();
    assert_eq!(second.until, 110);
    assert!(matches!(k.query(&c, first), Err(Fault::Stale)));
    let next = Query::Resume {
        cursor: second.cursor.unwrap(),
        budget: ONE,
    };
    assert!(matches!(k.query(&c, next.clone()), Err(Fault::Stale)));
    assert!(matches!(
        k.query(&Context { now: 110, ..c }, next),
        Err(Fault::Stale)
    ));
    let old = begin(&mut k);
    k.install(&Policy {
        version: 2,
        ..host("editor")
    })
    .unwrap();
    assert!(matches!(k.query(&c, old), Err(Fault::Stale)));
    let old = begin(&mut k);
    put(&mut k, &c, vec![from(90, "service")]).unwrap();
    assert!(matches!(k.query(&c, old), Err(Fault::Stale)));
}

#[test]
fn directed_dependency_route_ignores_shortcuts_and_keeps_the_evidence_in_order() {
    let mut k = setup(":memory:");
    let c = context("two-ends");
    put(
        &mut k,
        &c,
        vec![
            from(40, "project"),
            from(41, "replica"),
            from(42, "device"),
            from(43, "database"),
            Fact::link(40, 40, HasCopy, 41),
            Fact::Link {
                id: 41,
                source: 41,
                kind: HostedOn,
                target: 42,
                until: Some(110),
            },
            Fact::link(42, 42, Requires, 43),
            Fact::link(43, 40, Relay, 43),
            Fact::link(44, 43, Requires, 40),
            Fact::link(45, 40, ConceptOf, 6),
            Fact::link(46, 43, ConceptOf, 6),
        ],
    )
    .unwrap();
    let mut p = Policy::reader("limited", 1, 1, 500, [40, 41, 42, 43]);
    p.relations = Some([40, 42, 43, 44].into());
    k.install(&p).unwrap();
    let query = |k: &Kernel, ctx: &Context<'_>, reverse, scans, output| Query::DependencyRoute {
        from: reference(k, ctx, 40),
        to: reference(k, ctx, 43),
        reverse,
        budget: Budget { scans, output },
    };
    for reverse in [false, true] {
        let a = k.query(&c, query(&k, &c, reverse, 3, 3)).unwrap();
        assert_eq!(
            a.decision,
            Some(Decision::Connected {
                hops: 3,
                omitted: 0
            })
        );
        assert_eq!(ids(&a), [40, 41, 42, 43]);
        assert_eq!((a.until, a.scanned), (110, 3));
        let keys: Vec<_> = a.facts.iter().map(|d| d.fact.key()).collect();
        assert_eq!(keys, [Key::Link(40), Key::Link(41), Key::Link(42)]);
        let short = k.query(&c, query(&k, &c, reverse, 3, 2)).unwrap();
        assert_eq!(short.until, 110);
        assert_eq!(
            short.decision,
            Some(Decision::Connected {
                hops: 3,
                omitted: 1
            })
        );
        assert!(!short.truncated);
        let limited = k.query(&c, query(&k, &c, reverse, 2, 3)).unwrap();
        assert!(limited.truncated && limited.facts.is_empty());
        assert_eq!(limited.decision, Some(Decision::Unknown));
        for reader in [
            Context {
                subject: "limited",
                ..c
            },
            Context { now: 110, ..c },
        ] {
            let none = k
                .query(&reader, query(&k, &reader, reverse, 20, 3))
                .unwrap();
            assert_eq!(none.decision, Some(Decision::NoPathInScope));
            assert!(none.facts.is_empty());
        }
        let stale = query(&k, &c, reverse, 3, 3);
        let other = Context {
            subject: "limited",
            ..c
        };
        assert!(matches!(k.query(&other, stale), Err(Fault::Stale)));
    }
    let mut wire = json!({"op":"dependency_route","from":reference(&k,&c,40),"to":reference(&k,&c,43),"budget":{"output":3,"scans":3}});
    let q: Query = serde_json::from_value(wire.clone()).unwrap();
    assert_eq!(ids(&k.query(&c, q).unwrap()), [40, 41, 42, 43]);
    wire["to"] = wire["from"].clone();
    let same: Query = serde_json::from_value(wire).unwrap();
    assert!(matches!(k.query(&c, same), Err(Fault::Invalid(_))));
}
