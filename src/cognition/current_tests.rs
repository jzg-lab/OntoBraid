//! Exercises the public scoped entry point and its two log streams.
use super::*;
use Direction::*;
use Kind::*;
use LinkPolicy::*;

const PAGE: Budget = Budget {
    scans: 1,
    output: 1,
};
const FULL: Budget = Budget {
    scans: 64,
    output: 64,
};

fn sample(record: Edit, observed: i64, until: i64) -> Observation {
    Observation {
        record,
        source: "private-registry".into(),
        observed,
        until,
    }
}

fn registered(id: Id) -> Fact {
    seed()
        .into_iter()
        .find(|f| f.key() == Key::Link(id))
        .unwrap()
}

fn verify(k: &mut Kernel, id: Id, until: i64) {
    let observation = sample(Edit::Put(registered(id)), 101, until);
    assert!(k.observe_versioned(&observation, 101, 1).unwrap());
}

fn inspect(k: &mut Kernel, c: &Context<'_>, id: Id, policy: LinkPolicy) -> CurrentAnswer {
    k.query_current(
        c,
        Query::Relation {
            at: k.stamp(c).unwrap(),
            id,
        },
        policy,
    )
    .unwrap()
}

fn at(task: &str, now: i64) -> Context<'_> {
    Context {
        now,
        ..context(task)
    }
}

#[test]
fn unobserved_is_optional_but_bad_evidence_cannot_be_ignored() {
    let mut k = setup(":memory:");
    let c = at("states", 100);
    let answer = inspect(&mut k, &c, 1, WhenObserved);
    assert_eq!(answer.evidence.registered, 1);
    assert_eq!(ids(&answer.answer), [1, 2]);
    let first = inspect(&mut k, &c, 1, RequireObserved);
    assert_eq!(first.evidence.gaps[0].reason, LinkIssue::Missing);
    let fact = registered(1);
    let other = Fact::link(1, 1, HasCopy, 3);
    for (record, observed, until, now, reason) in [
        (Edit::Put(fact.clone()), 99, 200, 100, LinkIssue::Superseded),
        (Edit::Put(fact), 105, 106, 104, LinkIssue::Future),
        (Edit::Put(other), 107, 108, 107, LinkIssue::Mismatch),
        (
            Edit::Remove(Key::Link(1)),
            108,
            111,
            108,
            LinkIssue::Withdrawn,
        ),
    ] {
        k.observe(&sample(record, observed, until), observed)
            .unwrap();
        for policy in [WhenObserved, RequireObserved] {
            let result = inspect(&mut k, &at("states", now), 1, policy);
            assert_eq!(
                result.evidence.gaps,
                [LinkGap {
                    relation: 1,
                    reason
                }]
            );
            assert_eq!(result.answer.decision, Some(Decision::Unknown));
            assert!(result.answer.facts.is_empty() && result.answer.nodes.is_empty());
            if reason == LinkIssue::Future {
                assert_eq!(result.answer.until, observed);
            }
        }
    }
    let result = inspect(&mut k, &at("states", 111), 1, WhenObserved);
    assert_eq!(result.evidence.gaps[0].reason, LinkIssue::Expired);
    assert!(matches!(
        k.query_current(
            &c,
            Query::Details {
                object: reference(&k, &c, 1),
                wiki: false
            },
            WhenObserved
        ),
        Err(Fault::Invalid(_))
    ));
}

#[test]
fn a_disputed_owner_stays_unknown_until_resolved_or_the_assignment_itself_ends() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("fresh.sqlite");
    let mut k = setup(&path);
    let assignment = Fact::Link {
        id: 70,
        source: 31,
        kind: Owner,
        target: 21,
        until: Some(110),
    };
    let c = at("handoff", 100);
    put(&mut k, &c, vec![assignment.clone()]).unwrap();
    for id in [6, 7, 8] {
        verify(&mut k, id, 200);
    }
    let mut policy = Policy::reader("fresh", 1, 1, 200, []);
    policy.objects = None;
    policy.relations = None;
    k.install(&policy).unwrap();
    let guest = Context {
        subject: "fresh",
        task: "reader",
        now: 101,
    };
    k.begin_task(&guest).unwrap();
    let request = Query::Owner {
        object: reference(&k, &guest, 21),
    };
    let read = |k: &mut Kernel, now| {
        k.query_current(
            &Context {
                now,
                ..guest.clone()
            },
            request.clone(),
            RequireObserved,
        )
        .unwrap()
    };
    assert_eq!(read(&mut k, 101).answer.decision, Some(Decision::Unknown));
    let good = sample(Edit::Put(assignment), 101, 106);
    k.observe_versioned(&good, 101, 2).unwrap();
    assert_eq!(read(&mut k, 101).answer.decision, Some(Decision::Owner(31)));
    let bad = sample(Edit::Remove(Key::Link(70)), 102, 120);
    assert!(!k.observe_versioned(&bad, 102, 1).unwrap());
    assert!(matches!(
        k.observe_versioned(&bad, 102, 2),
        Err(Fault::Conflict)
    ));
    let admin = at("reader", 102);
    assert_eq!(owner(&mut k, &admin, 21), Decision::Owner(31));
    let blocked = read(&mut k, 102);
    assert_eq!(blocked.answer.decision, Some(Decision::Unknown));
    assert_eq!(ids(&blocked.answer), [21]);
    assert_eq!(blocked.evidence.gaps[0].reason, LinkIssue::Disputed);
    assert!(matches!(k.review_link_gaps(&guest), Err(Fault::Denied)));
    let report = k.review_link_gaps(&admin).unwrap();
    assert!(!report.partial);
    assert_eq!(report.review.findings.len(), 1);
    assert_eq!(report.review.findings[0].verdict, Verdict::Disputed);
    assert!(k.review(&admin).unwrap().findings.is_empty());
    let team = k
        .query_current(
            &admin,
            Query::MaintainedBy {
                owner: reference(&k, &admin, 5),
                limit: 10,
            },
            RequireObserved,
        )
        .unwrap();
    assert_eq!(ids(&team.answer), [20]);
    assert_eq!(team.answer.decision, Some(Decision::Unknown));
    drop(k);
    let mut k = Kernel::open(&path).unwrap();
    assert_eq!(read(&mut k, 103).answer.decision, Some(Decision::Unknown));
    let update = Observation {
        observed: 103,
        ..good
    };
    k.observe_versioned(&update, 103, 3).unwrap();
    let current = read(&mut k, 103);
    assert_eq!(current.answer.until, 106);
    assert_eq!(current.answer.decision, Some(Decision::Owner(31)));
    let admin = at("reader", 103);
    assert_eq!(
        k.review_link_gaps(&admin).unwrap().review.findings[0].verdict,
        Verdict::Consistent
    );
    let old = read(&mut k, 106);
    assert_eq!(old.answer.decision, Some(Decision::Unknown));
    let ended = read(&mut k, 110);
    assert_eq!(ended.answer.decision, Some(Decision::Owner(5)));
    assert_eq!(blocked.answer.at, ended.answer.at);
    let journal = k.journal(&at("reader", 110)).unwrap();
    assert!(journal.operations.is_empty());
    assert!(
        !serde_json::to_string(&journal)
            .unwrap()
            .contains("private-registry")
    );
}

#[test]
fn a_missing_exclusion_blocks_inheritance_and_does_not_affect_other_members() {
    let mut k = setup(":memory:");
    put(
        &mut k,
        &context("exception"),
        vec![Fact::link(91, 31, Excluded, 21)],
    )
    .unwrap();
    for id in [6, 7, 8] {
        verify(&mut k, id, 200);
    }
    let c = at("check", 101);
    for (id, expected) in [(20, Decision::Owner(5)), (21, Decision::Unknown)] {
        let q = Query::Owner {
            object: reference(&k, &c, id),
        };
        let r = k.query_current(&c, q, RequireObserved).unwrap();
        assert_eq!(r.answer.decision, Some(expected));
    }
}

#[test]
fn the_concept_bridge_controls_which_entities_are_reachable() {
    let mut k = setup(":memory:");
    let other = Fact::link(12, 20, ConceptOf, 7);
    put(&mut k, &context("bridge"), vec![other.clone()]).unwrap();
    for id in [9, 10, 11] {
        verify(&mut k, id, 160);
    }
    k.observe(&sample(Edit::Put(other), 101, 150), 101).unwrap();
    let c = at("bridge-read", 102);
    let q = walk(
        &k,
        &c,
        21,
        &[
            (Outgoing, ConceptOf),
            (Outgoing, Related("related".into())),
            (Incoming, ConceptOf),
        ],
        32,
    );
    let valid = k.query_current(&c, q.clone(), RequireObserved).unwrap();
    assert!(ids(&valid.answer).contains(&20));
    assert_eq!(valid.answer.until, 150);
    let remove = sample(Edit::Remove(Key::Link(11)), 102, 140);
    k.observe_versioned(&remove, 102, 2).unwrap();
    let stop = k.query_current(&c, q.clone(), WhenObserved).unwrap();
    assert!(!ids(&stop.answer).contains(&20));
    assert_eq!(stop.evidence.gaps[0].relation, 11);
    assert_eq!(stop.evidence.confirmed, 2);
    assert!(ids(&k.query(&c, q).unwrap()).contains(&20));
}

#[test]
fn both_directions_find_an_alternative_or_report_incomplete_coverage() {
    let mut k = setup(":memory:");
    let c = at("alternatives", 102);
    verify(&mut k, 2, 200);
    verify(&mut k, 4, 150);
    let revision = k.stamp(&c).unwrap().revision;
    k.attest_coverage(21, revision, 101, 200, "inventory")
        .unwrap();
    let route = |k: &mut Kernel, reverse| {
        let q = Query::DependencyRoute {
            from: reference(k, &c, 1),
            to: reference(k, &c, 21),
            reverse,
            budget: FULL,
        };
        k.query_current(&c, q, RequireObserved).unwrap()
    };
    for reverse in [false, true] {
        let r = route(&mut k, reverse);
        assert_eq!(
            r.answer.decision,
            Some(Decision::Connected {
                hops: 2,
                omitted: 0
            })
        );
        assert_eq!(ids(&r.answer), [1, 3, 21]);
        assert_eq!(r.answer.until, 150);
    }
    let deps = Query::Dependencies {
        object: reference(&k, &c, 1),
        budget: FULL,
        shared: true,
    };
    let d = k.query_current(&c, deps, RequireObserved).unwrap();
    assert_eq!(ids(&d.answer), [1, 3, 21]);
    let impact = Query::Impact {
        object: reference(&k, &c, 21),
        budget: FULL,
    };
    let r = k
        .query_current(&c, impact.clone(), RequireObserved)
        .unwrap();
    assert_eq!(r.answer.decision, Some(Decision::Affected));
    assert_eq!(r.answer.coverage_complete, Some(false));
    k.observe_versioned(&sample(Edit::Remove(Key::Link(4)), 102, 140), 102, 2)
        .unwrap();
    for reverse in [false, true] {
        assert_eq!(
            route(&mut k, reverse).answer.decision,
            Some(Decision::Unknown)
        );
    }
    let r = k.query_current(&c, impact, RequireObserved).unwrap();
    assert_eq!(r.answer.decision, Some(Decision::Unknown));
    assert_eq!(r.answer.coverage_complete, Some(false));
    assert!(r.answer.coverage.is_none());
}

#[test]
fn even_an_omitted_middle_step_bounds_the_answer() {
    let mut k = setup(":memory:");
    let c = at("hidden-step", 101);
    let links = vec![
        Fact::link(42, 1, Requires, 2),
        Fact::link(43, 2, Requires, 3),
        Fact::link(44, 3, Requires, 20),
    ];
    put(&mut k, &context("path"), links.clone()).unwrap();
    for (link, end) in links.into_iter().zip([180, 120, 180]) {
        k.observe(&sample(Edit::Put(link), 101, end), 101).unwrap();
    }
    let q = Query::Route {
        from: reference(&k, &c, 1),
        to: reference(&k, &c, 20),
        via: Hop {
            direction: Outgoing,
            kind: Some(Requires),
        },
        budget: Budget {
            scans: 10,
            output: 2,
        },
    };
    let r = k.query_current(&c, q.clone(), RequireObserved).unwrap();
    assert_eq!(r.answer.until, 120);
    assert_eq!(
        r.answer.decision,
        Some(Decision::Connected {
            hops: 3,
            omitted: 1
        })
    );
    let r = k
        .query_current(&at("hidden-step", 120), q, RequireObserved)
        .unwrap();
    assert_eq!(r.answer.decision, Some(Decision::Unknown));
    assert_eq!(r.evidence.gaps[0].reason, LinkIssue::Expired);
}

fn deps(k: &Kernel, c: &Context<'_>) -> Query {
    Query::Dependencies {
        object: reference(k, c, 1),
        shared: false,
        budget: PAGE,
    }
}
fn more(r: Answer) -> Query {
    assert!(r.truncated);
    Query::Resume {
        cursor: r.cursor.unwrap(),
        budget: FULL,
    }
}

#[test]
fn cursors_are_bound_to_the_evidence_policy_and_expire_with_the_prefix() {
    let mut k = setup(":memory:");
    let c = at("cursor", 101);
    verify(&mut k, 1, 104);
    let q = deps(&k, &c);
    let first = k.query_current(&c, q.clone(), RequireObserved).unwrap();
    assert_eq!(first.answer.until, 104);
    let next = more(first.answer);
    assert!(matches!(k.query(&c, next.clone()), Err(Fault::Stale)));
    assert!(matches!(
        k.query_current(&c, next.clone(), WhenObserved),
        Err(Fault::Stale)
    ));
    assert!(matches!(
        k.query_current(&at("another", 101), next.clone(), RequireObserved),
        Err(Fault::Stale)
    ));
    let old = more(k.query(&c, q.clone()).unwrap());
    assert!(matches!(
        k.query_current(&c, old.clone(), WhenObserved),
        Err(Fault::Stale)
    ));
    k.query(&c, old).unwrap();
    let second = more(k.query_current(&c, q, RequireObserved).unwrap().answer);
    assert!(
        k.query_current(&at("cursor", 103), next.clone(), RequireObserved)
            .is_ok()
    );
    assert!(matches!(
        k.query_current(&c, next, RequireObserved),
        Err(Fault::Stale)
    ));
    assert!(matches!(
        k.query_current(&at("cursor", 104), second, RequireObserved),
        Err(Fault::Stale)
    ));
}

#[test]
fn a_changed_or_newly_verified_prefix_cannot_be_reused_even_on_another_connection() {
    for external in [true, false] {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("two.sqlite");
        let mut reader = setup(&path);
        let mut writer = Kernel::open(&path).unwrap();
        let c = at("resume", 102);
        let q = walk(
            &reader,
            &c,
            1,
            &[(Outgoing, HasCopy), (Outgoing, HostedOn)],
            1,
        );
        let first = reader
            .query_current(&c, q.clone(), RequireObserved)
            .unwrap();
        assert_eq!(first.answer.scanned, 1);
        assert_eq!(first.evidence.blocked, 1);
        assert!(first.answer.facts.is_empty());
        let missing = more(first.answer);
        let modify = if external { &mut writer } else { &mut reader };
        verify(modify, 1, 190);
        assert!(matches!(
            reader.query_current(&c, missing, RequireObserved),
            Err(Fault::Stale)
        ));
        let r = reader
            .query_current(&c, q.clone(), RequireObserved)
            .unwrap();
        assert_eq!(r.evidence.confirmed, 1);
        let next = more(r.answer);
        let modify = if external { &mut writer } else { &mut reader };
        verify(modify, 7, 200);
        verify(modify, 3, 200);
        let ok = reader.query_current(&c, next, RequireObserved).unwrap();
        assert_eq!(ids(&ok.answer), [21]);
        assert_eq!(ok.evidence.blocked, 1);
        let first = reader.query_current(&c, q, RequireObserved).unwrap();
        let next = more(first.answer);
        let modify = if external { &mut writer } else { &mut reader };
        assert!(matches!(
            modify.observe_versioned(&sample(Edit::Remove(Key::Link(1)), 102, 150), 102, 1),
            Err(Fault::Conflict)
        ));
        assert!(matches!(
            reader.query_current(&c, next, RequireObserved),
            Err(Fault::Stale)
        ));
    }
}

#[test]
fn hidden_links_are_neither_examined_nor_listed_as_gaps() {
    let mut k = setup(":memory:");
    let guest = Context {
        subject: "scoped",
        task: "scoped-read",
        now: 105,
    };
    let mut p = Policy::reader("scoped", 1, 1, 190, [1, 2, 3]);
    p.relations = Some([1, 3].into());
    k.install(&p).unwrap();
    verify(&mut k, 1, 170);
    k.observe(&sample(Edit::Remove(Key::Link(2)), 101, 110), 101)
        .unwrap();
    k.observe(&sample(Edit::Remove(Key::Link(3)), 101, 110), 101)
        .unwrap();
    let q = Query::Dependencies {
        object: reference(&k, &guest, 1),
        shared: false,
        budget: FULL,
    };
    let r = k.query_current(&guest, q, RequireObserved).unwrap();
    assert_eq!(r.evidence.confirmed, 1);
    assert_eq!(r.evidence.blocked, 0);
    assert_eq!(r.answer.scanned, 1);
    assert_eq!(ids(&r.answer), [1, 2]);
    assert_eq!(r.answer.until, 170);
    assert!(r.answer.facts[0].evidence.is_none());
    for id in [2, 3] {
        let q = Query::Relation {
            at: k.stamp(&guest).unwrap(),
            id,
        };
        assert!(matches!(
            k.query_current(&guest, q, WhenObserved),
            Err(Fault::Denied)
        ));
    }
    let review = k.review_link_gaps(&at("scoped-read", 105)).unwrap();
    assert!(!review.partial && review.review.findings.is_empty());
}

#[test]
fn a_large_unknown_neighborhood_respects_scan_and_journal_limits() {
    let mut k = setup(":memory:");
    let c = at("wide", 101);
    let changes = (100..400)
        .flat_map(|id| [from(id, "device"), Fact::link(id, 1, Requires, id)])
        .collect();
    put(&mut k, &context("setup-wide"), changes).unwrap();
    let q = walk(&k, &c, 1, &[(Outgoing, Requires)], 260);
    let page = k.query_current(&c, q, RequireObserved).unwrap();
    assert_eq!(page.evidence.gaps.len(), 8);
    assert!(page.evidence.partial);
    assert_eq!(page.evidence.blocked, 260);
    assert_eq!(page.answer.scanned, 260);
    assert_eq!(ids(&page.answer), [1]);
    let last = k
        .query_current(&c, more(page.answer), RequireObserved)
        .unwrap();
    assert_eq!(last.evidence.blocked, 40);
    assert!(!last.answer.truncated);
    let review = k.review_link_gaps(&c).unwrap();
    assert!(review.partial);
    assert_eq!(review.review.findings.len(), 16);
    assert!(
        review
            .review
            .findings
            .iter()
            .all(|f| f.verdict == Verdict::MissingEvidence)
    );
    assert!(k.review(&c).unwrap().findings.is_empty());
}

#[test]
fn only_a_checked_continuation_installs_tracking_and_refreshes_replace_the_same_row() {
    let mut k = setup(":memory:");
    let c = at("tracking", 120);
    let installed = |k: &Kernel| {
        k.store
            .db
            .query_row(
                "SELECT EXISTS(SELECT 1 FROM sqlite_schema WHERE name='cognition_link_change')",
                [],
                |row| row.get::<_, bool>(0),
            )
            .unwrap()
    };
    verify(&mut k, 1, 180);
    assert!(!installed(&k));
    let q = deps(&k, &c);
    assert!(k.query(&c, q.clone()).unwrap().cursor.is_some());
    inspect(&mut k, &c, 1, RequireObserved);
    assert!(!installed(&k));
    let next = more(
        k.query_current(&c, q.clone(), RequireObserved)
            .unwrap()
            .answer,
    );
    assert!(installed(&k));
    for sequence in 2..=10 {
        k.observe_versioned(
            &sample(Edit::Put(registered(1)), 101 + sequence, 180),
            120,
            sequence,
        )
        .unwrap();
    }
    let n: i64 = k
        .store
        .db
        .query_row("SELECT count(*) FROM cognition_link_change", [], |r| {
            r.get(0)
        })
        .unwrap();
    assert_eq!(n, 1);
    assert!(matches!(
        k.query_current(&c, next, RequireObserved),
        Err(Fault::Stale)
    ));
    let next = more(k.query_current(&c, q, RequireObserved).unwrap().answer);
    k.observe(&sample(Edit::Put(registered(2)), 112, 190), 120)
        .unwrap();
    let answer = k.query_current(&c, next, RequireObserved).unwrap();
    assert!(ids(&answer.answer).contains(&3));
}

#[test]
fn legacy_observation_promoted_to_versioned_can_shorten_the_window() {
    let mut k = setup(":memory:");
    let c = at("legacy", 121);
    let sample1 = sample(Edit::Put(registered(1)), 110, 180);
    k.observe(&sample1, 110).unwrap();
    let first = k.query_current(&c, deps(&k, &c), RequireObserved).unwrap();
    assert_eq!(first.answer.until, 180);
    let cursor = more(first.answer);
    let shorter = Observation {
        until: 120,
        ..sample1
    };
    assert!(!k.observe_versioned(&shorter, 121, 1).unwrap());
    assert!(matches!(
        k.query_current(&c, cursor, RequireObserved),
        Err(Fault::Stale)
    ));
    let now = inspect(&mut k, &c, 1, RequireObserved);
    assert_eq!(now.evidence.gaps[0].reason, LinkIssue::Expired);
}
