use super::*;
use serde_json::json;

#[path = "knowledge_tests.rs"]
mod knowledge_tests;

fn host(name: &str) -> Policy {
    Policy {
        subject: name.into(),
        issued: 1,
        until: 1000,
        version: 1,
        objects: None,
        relations: None,
        fields: None,
        wiki: true,
        evidence: true,
        write: true,
        editable: None,
        confirm: true,
        audit: true,
    }
}
fn context(task: &str) -> Context<'_> {
    Context {
        subject: "editor",
        task,
        now: 100,
    }
}
fn put(k: &mut Kernel, ctx: &Context<'_>, facts: Vec<Fact>) -> Outcome<Stamp> {
    k.apply(
        ctx,
        &Batch {
            at: k.stamp(ctx)?,
            evidence: "l1".into(),
            changes: facts.into_iter().map(Edit::Put).collect(),
        },
    )
}
fn reference(k: &Kernel, ctx: &Context<'_>, id: Id) -> Reference {
    Reference {
        at: k.stamp(ctx).unwrap(),
        id,
    }
}
fn from(id: Id, t: &str) -> Fact {
    Fact::object(id, Class::Entity(t.into()), format!("{t}-{id}"))
}
fn seed() -> Vec<Fact> {
    use Kind::*;
    vec![
        from(1, "project"),
        from(2, "replica"),
        from(3, "replica"),
        from(20, "device"),
        from(21, "device"),
        from(30, "device"),
        from(31, "person"),
        from(32, "device"),
        Fact::object(4, Class::Group, "overseas"),
        Fact::object(5, Class::Group, "operations"),
        Fact::object(6, Class::Concept, "server"),
        Fact::object(7, Class::Concept, "rental"),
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
        Fact::link(11, 6, Related("related".into()), 7),
        Fact::Layer {
            object: 21,
            layer: "devices".into(),
        },
        Fact::Layer {
            object: 21,
            layer: "services".into(),
        },
        Fact::Layer {
            object: 1,
            layer: "projects".into(),
        },
    ]
}
fn setup(path: impl AsRef<std::path::Path>) -> Kernel {
    let mut k = Kernel::open(path).unwrap();
    k.install(&host("editor")).unwrap();
    put(&mut k, &context("base"), seed()).unwrap();
    k
}

#[test]
fn only_the_host_can_close_and_review_a_recorded_task() {
    let dir = tempfile::tempdir().unwrap();
    let file = dir.path().join("task.sqlite");
    let mut k = setup(&file);
    let guest = Context {
        subject: "guest",
        task: "first",
        now: 101,
    };
    let reviewer = Context {
        subject: "editor",
        ..guest.clone()
    };
    k.install(&Policy::reader("guest", 1, 1, 102, [1])).unwrap();
    k.begin_task(&guest).unwrap();
    assert!(matches!(k.begin_task(&guest), Err(Fault::Conflict)));
    k.trace_tool(&guest, "overview", json!({"nodes":1}))
        .unwrap();
    assert!(matches!(
        k.trace_tool(&reviewer, "overview", json!({})),
        Err(Fault::Denied)
    ));
    assert!(matches!(k.recent_tasks(&guest, 1), Err(Fault::Denied)));
    assert!(matches!(
        k.end_task(&guest, TaskState::Completed),
        Err(Fault::Denied)
    ));
    assert!(matches!(k.review_task(&reviewer), Err(Fault::Conflict)));
    let later = Context {
        now: 102,
        ..reviewer
    };
    k.end_task(&later, TaskState::Interrupted).unwrap();
    assert!(matches!(
        k.end_task(&later, TaskState::Completed),
        Err(Fault::Conflict)
    ));
    assert!(matches!(
        k.trace_tool(&guest, "overview", json!({})),
        Err(Fault::Denied)
    ));
    drop(k);
    let mut k = Kernel::open(&file).unwrap();
    assert!(k.review_task(&later).unwrap().corrected.is_empty());
    let row = k.task_entry(&later).unwrap();
    assert_eq!(row.state, TaskState::Interrupted);
    assert_eq!(row.last_tool.as_deref(), Some("overview"));
    assert_eq!(row.actor, "guest");
    assert_eq!(k.journal(&later).unwrap().actions.len(), 1);
}

#[test]
fn only_one_reply_can_follow_a_completed_task_from_the_same_subject() {
    let dir = tempfile::tempdir().unwrap();
    let file = dir.path().join("delivery.sqlite");
    let mut k = setup(&file);
    k.install(&Policy::reader("guest", 1, 1, 110, [1])).unwrap();
    let done = context("done");
    let guest = Context {
        subject: "guest",
        ..done.clone()
    };
    let reply =
        |k: &Kernel, c: &Context<'_>| k.trace_delivery(c, "项目登记已核对".into(), 2, Some(523));
    k.begin_task(&guest).unwrap();
    assert!(matches!(reply(&k, &guest), Err(Fault::Denied)));
    k.trace_tool(&guest, "overview", json!({"nodes":1}))
        .unwrap();
    k.end_task(&done, TaskState::Completed).unwrap();
    k.review_task(&done).unwrap();
    assert!(matches!(reply(&k, &done), Err(Fault::Denied)));
    reply(&k, &guest).unwrap();
    drop(k);
    let k = Kernel::open(&file).unwrap();
    assert!(matches!(reply(&k, &guest), Err(Fault::Denied)));
    let trail = k.journal(&done).unwrap();
    assert_eq!(trail.actions.len(), 2);
    assert!(
        matches!(&trail.actions[1].event, Event::Delivery { turns: 2, tokens: Some(523), text } if text == "项目登记已核对")
    );
    let other = Context {
        task: "stopped",
        ..guest
    };
    k.begin_task(&other).unwrap();
    k.end_task(&context("stopped"), TaskState::Interrupted)
        .unwrap();
    assert!(matches!(reply(&k, &other), Err(Fault::Denied)));
}

#[test]
fn reserved_new_relation_is_exact_and_bound_to_the_policy_version() {
    let dir = tempfile::tempdir().unwrap();
    let mut k = setup(dir.path().join("reservation.sqlite"));
    let mut p = Policy::reader("writer", 1, 1, 200, [1, 30]);
    p.relations = Some([55].into());
    p.write = true;
    p.editable = Some([Key::Link(55)].into());
    let c = Context {
        subject: "writer",
        task: "builder",
        now: 101,
    };
    let f = Fact::link(55, 30, Kind::Builds, 1);
    k.install(&p).unwrap();
    assert!(matches!(
        put(&mut k, &c, vec![f.clone()]),
        Err(Fault::Denied)
    ));
    k.reserve_link(&c, &f).unwrap();
    for bad in [
        Fact::link(55, 1, Kind::Builds, 30),
        Fact::link(55, 30, Kind::Relay, 1),
        Fact::link(56, 30, Kind::Builds, 1),
    ] {
        assert!(matches!(put(&mut k, &c, vec![bad]), Err(Fault::Denied)));
    }
    p.version = 2;
    k.install(&p).unwrap();
    assert!(matches!(
        put(&mut k, &c, vec![f.clone()]),
        Err(Fault::Denied)
    ));
    k.reserve_link(&c, &f).unwrap();
    put(&mut k, &c, vec![f]).unwrap();
    let b = Batch {
        at: k.stamp(&c).unwrap(),
        changes: vec![Edit::Remove(Key::Link(55))],
        evidence: "remove".into(),
    };
    assert!(matches!(k.apply(&c, &b), Err(Fault::Denied)));
}

#[test]
fn current_registry_gap_cannot_be_filled_with_a_cached_negative_observation() {
    let dir = tempfile::tempdir().unwrap();
    let mut k = setup(dir.path().join("review.sqlite"));
    k.install(&host("reviewer")).unwrap();
    let c = context("disputed");
    let r = Context {
        subject: "reviewer",
        ..c.clone()
    };
    let key = Key::Link(55);
    let negative = Observation {
        record: Edit::Remove(key.clone()),
        source: "registry".into(),
        observed: 100,
        until: 160,
    };
    k.observe(&negative, 100).unwrap();
    k.begin_task(&c).unwrap();
    put(&mut k, &c, vec![Fact::link(55, 30, Kind::Builds, 1)]).unwrap();
    k.end_task(&r, TaskState::Completed).unwrap();
    let unknown = k.review_current(&r, &Default::default()).unwrap();
    assert!(unknown.corrected.is_empty());
    assert_eq!(unknown.review.findings[0].verdict, Verdict::MissingEvidence);
    assert_eq!(k.pending_change(&r, &key).unwrap(), Some(c.task.into()));
    let at = unknown.review.at;
    k.note_pending(&r, &key, &at, "verify independently")
        .unwrap();
    k.note_pending(&r, &key, &at, "ignored duplicate").unwrap();
    assert_eq!(
        k.review_note(&r, &key).unwrap().as_deref(),
        Some("verify independently")
    );
    assert_eq!(k.decisions(&r, 10).unwrap().len(), 1);
    let later = Context {
        now: 101,
        ..r.clone()
    };
    k.observe(
        &Observation {
            observed: 101,
            ..negative
        },
        101,
    )
    .unwrap();
    let keys = [key.clone()].into();
    let fixed = k.review_current(&later, &keys).unwrap();
    assert_eq!(fixed.corrected, vec![key.clone()]);
    assert_eq!(
        k.review_current(&later, &keys).unwrap().corrected,
        fixed.corrected
    );
    assert!(k.review_note(&later, &key).unwrap().is_none());
    assert!(matches!(
        k.note_pending(&later, &key, &at, "late advice"),
        Err(Fault::Stale)
    ));
    assert_eq!(k.journal(&later).unwrap().operations.len(), 2);
    assert_eq!(k.pending_change(&later, &key).unwrap(), None);
}
fn walk(
    k: &Kernel,
    ctx: &Context<'_>,
    root: Id,
    steps: &[(Direction, Kind)],
    count: usize,
) -> Query {
    let steps = steps
        .iter()
        .map(|(direction, kind)| Hop {
            direction: *direction,
            kind: Some(kind.clone()),
        })
        .collect();
    Query::Explore {
        walk: Walk {
            root: reference(k, ctx, root),
            steps,
            repeat: false,
        },
        budget: Budget {
            scans: count,
            output: count,
        },
    }
}
fn ids(a: &Answer) -> Vec<Id> {
    a.nodes.iter().map(|n| n.id).collect()
}

#[test]
fn search_preserves_exact_alias_evidence_without_hiding_other_candidates() {
    let mut k = setup(":memory:");
    let c = context("names");
    let mut target = Fact::object(41, Class::Entity("database".into()), "S210");
    if let Fact::Object { aliases, .. } = &mut target {
        *aliases = vec!["s21-archive".into(), "S21".into()];
    }
    put(
        &mut k,
        &c,
        vec![
            target,
            Fact::object(42, Class::Entity("database".into()), "s21"),
            Fact::object(43, Class::Entity("database".into()), "s21-backup"),
            Fact::object(44, Class::Entity("service".into()), "S21"),
            Fact::object(45, Class::Concept, "s21"),
        ],
    )
    .unwrap();
    let search = |after| Query::Search {
        term: "s21".into(),
        after,
        limit: 1,
    };
    let a = k.query(&c, search(None)).unwrap();
    assert_eq!(ids(&a), [41]);
    assert_eq!(a.nodes[0].matched.as_deref(), Some("S21"));
    assert!(a.truncated && a.after.is_some());
    let b = k.query(&c, search(a.after)).unwrap();
    assert_eq!(ids(&b), [42]);
    assert_eq!(b.nodes[0].matched.as_deref(), Some("s21"));
    let last = k
        .query(
            &c,
            Query::Search {
                term: "s21".into(),
                after: b.after,
                limit: 8,
            },
        )
        .unwrap();
    assert_eq!(ids(&last), [43, 44, 45]);
    assert_eq!(last.nodes[0].matched.as_deref(), Some("s21-backup"));
    assert!(!last.truncated);
    let exact = |class, after| Query::ResolveName {
        term: "s21".into(),
        class,
        after,
        limit: 1,
    };
    let db = Class::Entity("database".into());
    let first = k.query(&c, exact(db.clone(), None)).unwrap();
    assert_eq!(ids(&first), [41]);
    assert_eq!(first.nodes[0].matched.as_deref(), Some("S21"));
    assert!(first.truncated);
    let second = k.query(&c, exact(db.clone(), first.after.clone())).unwrap();
    assert_eq!(ids(&second), [42]);
    assert!(!second.truncated);
    assert_eq!(
        ids(&k.query(&c, exact(Class::Concept, None)).unwrap()),
        [45]
    );
    assert!(matches!(
        k.query(&c, exact(Class::Entity(" ".into()), None)),
        Err(Fault::Invalid(_))
    ));
    k.install(&Policy::reader("one", 1, 1, 500, [41, 43, 44]))
        .unwrap();
    let limited = Context {
        subject: "one",
        ..c
    };
    let single = k.query(&limited, exact(db.clone(), None)).unwrap();
    assert_eq!(ids(&single), [41]);
    assert!(!single.truncated && single.after.is_none());
    assert!(matches!(
        k.query(&limited, exact(db, first.after)),
        Err(Fault::Stale)
    ));
}

#[test]
fn read_tool_descriptions_are_available_by_operation() {
    let descriptions: BTreeMap<String, String> =
        serde_json::from_str(READ_TOOL_DESCRIPTIONS_ZH).unwrap();
    let operations = [
        "overview",
        "plane",
        "centers",
        "search",
        "resolve_name",
        "details",
        "filter",
        "owner",
        "maintained_by",
        "explore",
        "dependencies",
        "resume",
        "relation",
        "route",
        "dependency_route",
        "impact",
    ];
    assert_eq!(descriptions.len(), operations.len());
    for op in operations {
        assert!(!descriptions[op].trim().is_empty());
    }
    assert!(descriptions["dependencies"].contains("has_copy"));
}

fn owner(k: &mut Kernel, c: &Context<'_>, id: Id) -> Decision {
    k.query(
        c,
        Query::Owner {
            object: reference(k, c, id),
        },
    )
    .unwrap()
    .decision
    .unwrap()
}
fn details(k: &mut Kernel, c: &Context<'_>, id: Id) -> Answer {
    k.query(
        c,
        Query::Details {
            object: reference(k, c, id),
            wiki: true,
        },
    )
    .unwrap()
}

#[test]
fn local_project_moves_between_layers_and_reopens() {
    use Direction::*;
    use Kind::*;
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("site.sqlite");
    let mut k = setup(&path);
    let c = context("site");
    let start = k
        .query(
            &c,
            walk(
                &k,
                &c,
                1,
                &[
                    (Outgoing, HasCopy),
                    (Outgoing, HostedOn),
                    (Outgoing, ConceptOf),
                ],
                8,
            ),
        )
        .unwrap();
    assert_eq!(ids(&start), [1, 2, 3, 21, 6, 7]);
    assert_eq!(start.facts.len(), 6);
    assert_eq!(start.nodes[3].layers, ["devices", "services"]);
    assert_eq!(
        ids(&k
            .query(&c, walk(&k, &c, 21, &[(Incoming, HostedOn)], 10))
            .unwrap()),
        [21, 2, 3]
    );
    assert_eq!(
        ids(&k
            .query(&c, walk(&k, &c, 7, &[(Incoming, ConceptOf)], 10))
            .unwrap()),
        [7, 21]
    );
    k.checkpoint().unwrap();
    k.apply(
        &c,
        &Batch {
            at: start.at.clone(),
            evidence: "layout".into(),
            changes: vec![Edit::Remove(Key::Layer(21, "services".into()))],
        },
    )
    .unwrap();
    drop(k);
    let mut k = Kernel::open(&path).unwrap();
    assert!(k.mapping_limit().is_some());
    assert_eq!(details(&mut k, &c, 21).nodes[0].layers, ["devices"]);
    assert_eq!(
        ids(&k
            .query(&c, walk(&k, &c, 21, &[(Incoming, HostedOn)], 8))
            .unwrap()),
        [21, 2, 3]
    );
    assert!(matches!(
        k.query(
            &c,
            Query::Owner {
                object: start.reference(21).unwrap()
            }
        ),
        Err(Fault::Stale)
    ));
    assert!(Store::open(&path).is_err());
}

#[test]
fn forbidden_crossings_and_group_cycles_roll_back() {
    let mut k = setup(":memory:");
    let c = context("reject");
    for f in [
        Fact::link(20, 4, Kind::ConceptOf, 6),
        Fact::link(20, 6, Kind::ConceptOf, 21),
        Fact::link(20, 6, Kind::Related("host".into()), 21),
        Fact::link(20, 4, Kind::Member, 6),
        Fact::Layer {
            object: 6,
            layer: "bad".into(),
        },
        Fact::link(20, 4, Kind::Member, 4),
        Fact::object(21, Class::Concept, "changed"),
        Fact::Agreement {
            id: 20,
            meaning: "bad".into(),
            parties: vec![
                Party {
                    object: 21,
                    role: "a".into(),
                },
                Party {
                    object: 6,
                    role: "b".into(),
                },
            ],
            condition: None,
        },
    ] {
        assert!(put(&mut k, &c, vec![from(40, "device"), f]).is_err());
        assert_eq!(k.stamp(&c).unwrap().revision, 1);
    }
    assert!(
        put(
            &mut k,
            &c,
            vec![
                Fact::link(20, 4, Kind::Member, 5),
                Fact::link(21, 5, Kind::Member, 4)
            ]
        )
        .is_err()
    );
    assert!(k.journal(&c).unwrap().operations.is_empty());
    put(
        &mut k,
        &c,
        vec![
            Fact::link(20, 4, Kind::Related("a".into()), 5),
            Fact::link(21, 5, Kind::Related("b".into()), 4),
        ],
    )
    .unwrap();
}
#[test]
fn explicit_takeover_does_not_change_membership_or_future_policy() {
    let mut k = setup(":memory:");
    let c = context("handover");
    assert_eq!(owner(&mut k, &c, 21), Decision::Owner(5));
    let overview = Query::Overview {
        after: None,
        limit: 64,
    };
    assert!(!ids(&k.query(&c, overview.clone()).unwrap()).contains(&21));
    put(&mut k, &c, vec![Fact::link(12, 31, Kind::Owner, 21)]).unwrap();
    put(
        &mut k,
        &c,
        vec![from(22, "device"), Fact::link(13, 4, Kind::Member, 22)],
    )
    .unwrap();
    for (node, expected) in [(21, 31), (20, 5), (22, 5)] {
        assert_eq!(owner(&mut k, &c, node), Decision::Owner(expected));
    }
    assert!(ids(&k.query(&c, overview).unwrap()).contains(&21));
    assert_eq!(
        ids(&k
            .query(
                &c,
                Query::MaintainedBy {
                    owner: reference(&k, &c, 5),
                    limit: 50
                }
            )
            .unwrap()),
        [20, 22]
    );
    put(&mut k, &c, vec![Fact::link(14, 32, Kind::Owner, 21)]).unwrap();
    assert_eq!(owner(&mut k, &c, 21), Decision::Conflict);
    let batch = Batch {
        at: k.stamp(&c).unwrap(),
        evidence: "undo".into(),
        changes: vec![Edit::Remove(Key::Link(12)), Edit::Remove(Key::Link(14))],
    };
    k.apply(&c, &batch).unwrap();
    assert_eq!(owner(&mut k, &c, 21), Decision::Owner(5));
    let batch = Batch {
        at: k.stamp(&c).unwrap(),
        evidence: "list".into(),
        changes: vec![Edit::Put(Fact::link(8, 5, Kind::Summary, 4))],
    };
    k.confirm(&c, &batch).unwrap();
    assert_eq!(owner(&mut k, &c, 22), Decision::Unknown);
}

#[test]
fn concepts_supply_definitions_without_values_or_wiki_leakage() {
    let mut k = setup(":memory:");
    let c = context("fields");
    let define = |object, field: &str, unit: &str| Fact::Define {
        object,
        field: field.into(),
        definition: Definition {
            format: DataType::Number,
            meaning: field.into(),
            unit: Some(unit.into()),
            required: true,
        },
    };
    let agreement = Fact::Agreement {
        id: 20,
        meaning: "build".into(),
        parties: vec![
            Party {
                object: 21,
                role: "builder".into(),
            },
            Party {
                object: 30,
                role: "relay".into(),
            },
            Party {
                object: 1,
                role: "project".into(),
            },
        ],
        condition: Some("together".into()),
    };
    put(
        &mut k,
        &c,
        vec![
            define(6, "memory", "GiB"),
            define(7, "rent", "JPY"),
            Fact::link(12, 20, Kind::ConceptOf, 6),
            Fact::Attribute {
                object: 21,
                field: "memory".into(),
                value: json!(128),
                unit: Some("GiB".into()),
            },
            Fact::Wiki {
                object: 21,
                text: "my note".into(),
            },
            Fact::Wiki {
                object: 6,
                text: "private concept".into(),
            },
            agreement.clone(),
        ],
    )
    .unwrap();
    let details21 = details(&mut k, &c, 21);
    assert_eq!(details21.fields.len(), 2);
    assert!(details21.fields["rent"].value.is_none());
    assert!(!details21.fields["memory"].conflict);
    assert!(
        !serde_json::to_string(&details21)
            .unwrap()
            .contains("private concept")
    );
    assert_eq!(details(&mut k, &c, 20).fields.len(), 1);
    assert!(details(&mut k, &c, 20).fields["memory"].value.is_none());
    assert!(
        details(&mut k, &c, 30)
            .facts
            .iter()
            .any(|doc| doc.fact == agreement)
    );
    put(&mut k, &c, vec![define(7, "memory", "GB")]).unwrap();
    assert!(details(&mut k, &c, 21).fields["memory"].conflict);
    let p = Policy {
        relations: Some([9, 20].into()),
        ..Policy::reader("guest", 1, 1, 200, [6, 21])
    };
    k.install(&p).unwrap();
    let guest = Context {
        subject: "guest",
        ..c.clone()
    };
    let answer = details(&mut k, &guest, 21);
    assert!(answer.fields.is_empty());
    assert_eq!(ids(&answer), [21, 6]);
    assert_eq!(answer.facts.len(), 1);
    assert!(answer.facts[0].evidence.is_none());
    assert!(matches!(k.journal(&guest), Err(Fault::Denied)));
}

#[test]
fn scoped_pages_do_not_expose_hidden_results_or_authorize_calls() {
    use Direction::*;
    let mut k = setup(":memory:");
    let c = Context {
        subject: "guest",
        ..context("access")
    };
    let p = Policy {
        relations: None,
        ..Policy::reader("guest", 1, 1, 200, [1, 2, 3, 21])
    };
    k.install(&p).unwrap();
    let q = walk(
        &k,
        &c,
        1,
        &[(Outgoing, Kind::HasCopy), (Outgoing, Kind::HostedOn)],
        1,
    );
    let mut a = k.query(&c, q.clone()).unwrap();
    let mut all = ids(&a);
    let mut count = a.scanned;
    while let Some(cursor) = a.cursor {
        a = k
            .query(
                &c,
                Query::Resume {
                    cursor,
                    budget: Budget {
                        scans: 1,
                        output: 1,
                    },
                },
            )
            .unwrap();
        all.extend(ids(&a));
        count += a.scanned;
    }
    assert_eq!(all, [1, 2, 3, 21]);
    assert_eq!(count, 4);
    let cursor = k.query(&c, q.clone()).unwrap().cursor.unwrap();
    let resume = Query::Resume {
        cursor,
        budget: Budget {
            scans: 1,
            output: 1,
        },
    };
    assert!(matches!(
        k.query(&context("access"), resume.clone()),
        Err(Fault::Stale)
    ));
    assert!(matches!(
        put(&mut k, &c, vec![from(21, "device")]),
        Err(Fault::Denied)
    ));
    k.install(&Policy {
        objects: Some([1, 3].into()),
        version: 2,
        ..p.clone()
    })
    .unwrap();
    assert!(matches!(k.install(&p), Err(Fault::Stale)));
    assert!(matches!(k.query(&c, resume), Err(Fault::Stale)));
    assert!(matches!(k.query(&c, q), Err(Fault::Stale)));
    let a = k
        .query(&c, walk(&k, &c, 1, &[(Outgoing, Kind::HasCopy)], 1))
        .unwrap();
    assert_eq!(ids(&a), [1, 3]);
    assert_eq!(a.scanned, 1);
    assert!(!a.truncated);
    assert!(
        k.query(
            &c,
            Query::Search {
                term: "device".into(),
                after: None,
                limit: 1
            }
        )
        .unwrap()
        .nodes
        .is_empty()
    );
    assert!(matches!(
        k.stamp(&Context { now: 200, ..c }),
        Err(Fault::Denied)
    ));
}

#[test]
fn review_uses_both_logs_and_independent_registration() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("logs.sqlite");
    let mut k = setup(&path);
    let c = context("q2");
    let misread = Fact::link(30, 1, Kind::Builds, 30);
    let missed = Fact::link(31, 1, Kind::HasCopy, 33);
    let missing_device = Fact::link(32, 33, Kind::HostedOn, 30);
    put(&mut k, &c, vec![misread.clone()]).unwrap();
    let receipt = Receipt {
        request: "attempt1".into(),
        initiator: 31,
        relay: Some(30),
        executor: 21,
        observed: 99,
        inspected: vec![Key::Object(33), missed.key(), missing_device.key()],
    };
    assert!(k.receipt(&c, receipt.clone()).unwrap());
    assert!(!k.receipt(&c, receipt.clone()).unwrap());
    assert!(
        k.receipt(
            &c,
            Receipt {
                executor: 30,
                ..receipt.clone()
            }
        )
        .is_err()
    );
    let review = Context {
        subject: "reviewer",
        now: 120,
        ..c.clone()
    };
    k.install(&host("reviewer")).unwrap();
    assert!(
        k.review(&review)
            .unwrap()
            .findings
            .iter()
            .all(|f| f.verdict == Verdict::MissingEvidence)
    );
    for edit in [
        Edit::Remove(misread.key()),
        Edit::Put(from(33, "replica")),
        Edit::Put(missed.clone()),
        Edit::Put(missing_device.clone()),
    ] {
        let obs = Observation {
            record: edit.clone(),
            source: "registry".into(),
            observed: 110,
            until: 200,
        };
        assert!(k.observe(&obs, 120).unwrap());
        assert!(
            !k.observe(
                &Observation {
                    observed: 99,
                    ..obs.clone()
                },
                120
            )
            .unwrap()
        );
        assert!(k.reconcile(&review, &edit.key()).unwrap().is_some());
        assert!(k.reconcile(&review, &edit.key()).unwrap().is_none());
    }
    let log = k.journal(&review).unwrap();
    assert_eq!(log.operations.len(), 5);
    assert!(matches!(&log.actions[1].event,Event::Execution(r) if r==&receipt));
    assert_eq!(
        log.operations[1].delta.before.as_ref().unwrap().fact,
        misread
    );
    assert!(log.operations[1].delta.after.is_none());
    assert_eq!(
        ids(&k
            .query(
                &review,
                walk(&k, &review, 30, &[(Direction::Incoming, Kind::HostedOn)], 5)
            )
            .unwrap()),
        [30, 33]
    );
    drop(k);
    let k = Kernel::open(&path).unwrap();
    assert_eq!(k.journal(&review).unwrap().operations.len(), 5);
    assert!(
        k.review(&review)
            .unwrap()
            .findings
            .iter()
            .all(|f| matches!(f.verdict, Verdict::Consistent | Verdict::Superseded))
    );
}

#[test]
fn registry_cannot_replace_later_user_decision() {
    let mut k = setup(":memory:");
    let c = context("q2");
    let id = Key::Link(30);
    put(&mut k, &c, vec![Fact::link(30, 1, Kind::Builds, 30)]).unwrap();
    k.observe(
        &Observation {
            record: Edit::Remove(id.clone()),
            source: "q3".into(),
            observed: 110,
            until: 200,
        },
        110,
    )
    .unwrap();
    let later = Context {
        now: 115,
        ..context("explicit")
    };
    put(&mut k, &later, vec![Fact::link(30, 1, Kind::Builds, 21)]).unwrap();
    let r = Context { now: 150, ..c };
    assert_eq!(
        k.review(&r).unwrap().findings[0].verdict,
        Verdict::Superseded
    );
    assert!(k.reconcile(&r, &id).unwrap().is_none());
    assert_eq!(
        k.review(&Context { now: 200, ..r }).unwrap().findings[0].verdict,
        Verdict::Expired
    );
}

#[test]
fn compressed_routes_respect_hidden_and_expired_intermediate_links() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("trace.sqlite");
    let mut k = setup(&path);
    let c = context("trace");
    let mut items = vec![];
    for n in 100..=112 {
        items.push(from(n, "service"));
        if n > 100 {
            items.push(Fact::Link {
                id: n,
                kind: Kind::Requires,
                source: n - 1,
                target: n,
                until: (n == 106).then_some(110),
            });
        }
    }
    items.push(Fact::link(155, 100, Kind::Related("backup".into()), 112));
    put(&mut k, &c, items).unwrap();
    k.checkpoint().unwrap();
    drop(k);
    let mut k = Kernel::open(&path).unwrap();
    let route = |k: &mut Kernel, c: &Context<'_>, kind: Kind, n| {
        k.query(
            c,
            Query::Route {
                from: reference(k, c, 100),
                to: reference(k, c, 112),
                via: Hop {
                    direction: Direction::Outgoing,
                    kind: Some(kind),
                },
                budget: Budget {
                    scans: n,
                    output: 2,
                },
            },
        )
        .unwrap()
    };
    let a = route(&mut k, &c, Kind::Requires, 12);
    assert_eq!(ids(&a), [100, 101, 111, 112]);
    assert_eq!(
        a.decision,
        Some(Decision::Connected {
            hops: 12,
            omitted: 10
        })
    );
    assert_eq!(a.until, 110);
    assert!(route(&mut k, &c, Kind::Requires, 11).truncated);
    assert_eq!(
        route(
            &mut k,
            &Context {
                now: 110,
                ..c.clone()
            },
            Kind::Requires,
            12
        )
        .decision,
        Some(Decision::NoPathInScope)
    );
    assert_eq!(
        route(&mut k, &c, Kind::Related("different".into()), 12).decision,
        Some(Decision::NoPathInScope)
    );
    assert_eq!(
        route(&mut k, &c, Kind::Related("backup".into()), 12).decision,
        Some(Decision::Connected {
            hops: 1,
            omitted: 0
        })
    );
    k.install(&Policy {
        relations: None,
        ..Policy::reader("guest", 1, 1, 200, (100..=112).filter(|x| *x != 105))
    })
    .unwrap();
    let blocked = route(
        &mut k,
        &Context {
            subject: "guest",
            ..c
        },
        Kind::Requires,
        12,
    );
    assert_eq!(blocked.decision, Some(Decision::NoPathInScope));
    assert_eq!(ids(&blocked), [100]);
}

#[test]
fn impact_requires_independent_coverage_and_a_fresh_confirmation() {
    let mut k = setup(":memory:");
    let c = context("impact");
    let check = |k: &mut Kernel, id, budget| {
        k.query(
            &c,
            Query::Impact {
                object: reference(k, &c, id),
                budget: Budget {
                    scans: budget,
                    output: budget,
                },
            },
        )
        .unwrap()
    };
    assert_eq!(check(&mut k, 30, 5).decision, Some(Decision::Unknown));
    let first = k.stamp(&c).unwrap();
    k.attest_coverage(30, first.revision, c.now, 150, "registry")
        .unwrap();
    assert_eq!(check(&mut k, 30, 5).decision, Some(Decision::NoneInScope));
    let a = check(&mut k, 21, 1);
    assert_eq!(a.decision, Some(Decision::Affected));
    assert!(a.truncated);
    let batch = Batch {
        at: first.clone(),
        evidence: "proposed".into(),
        changes: vec![Edit::Remove(Key::Link(3))],
    };
    assert!(k.preview(&c, &batch).unwrap().needs_confirmation);
    assert!(matches!(k.apply(&c, &batch), Err(Fault::Confirmation)));
    assert_eq!(k.stamp(&c).unwrap(), first);
    assert!(k.journal(&c).unwrap().operations.is_empty());
    put(&mut k, &c, vec![Fact::link(34, 1, Kind::Requires, 3)]).unwrap();
    assert!(matches!(k.confirm(&c, &batch), Err(Fault::Stale)));
    assert_eq!(check(&mut k, 30, 5).decision, Some(Decision::Unknown));
    let batch = Batch {
        at: k.stamp(&c).unwrap(),
        ..batch
    };
    k.confirm(&c, &batch).unwrap();
    assert_eq!(ids(&check(&mut k, 21, 8)), [21, 3, 1]);
}

#[test]
fn scoped_editor_can_only_reassign_the_selected_owner() {
    let mut k = setup(":memory:");
    let c = context("single-record");
    put(&mut k, &c, vec![Fact::link(78, 5, Kind::Owner, 21)]).unwrap();
    let guest = Context {
        subject: "delegate",
        ..c.clone()
    };
    k.install(&Policy {
        editable: Some([Key::Link(78)].into()),
        confirm: false,
        audit: false,
        evidence: false,
        ..host("delegate")
    })
    .unwrap();
    put(&mut k, &guest, vec![Fact::link(78, 31, Kind::Owner, 21)]).unwrap();
    assert_eq!(owner(&mut k, &c, 21), Decision::Owner(31));
    for edit in [
        Fact::link(78, 31, Kind::Owner, 20),
        Fact::link(78, 31, Kind::Requires, 21),
        from(21, "device"),
    ] {
        assert!(matches!(
            put(&mut k, &guest, vec![edit]),
            Err(Fault::Denied)
        ));
    }
    let batch = Batch {
        at: k.stamp(&guest).unwrap(),
        evidence: "release".into(),
        changes: vec![Edit::Remove(Key::Link(78))],
    };
    assert!(
        k.preview(&guest, &batch).unwrap().changes[0]
            .before
            .as_ref()
            .unwrap()
            .evidence
            .is_none()
    );
    k.apply(&guest, &batch).unwrap();
    assert!(matches!(
        put(&mut k, &guest, vec![Fact::link(78, 31, Kind::Owner, 20)]),
        Err(Fault::Denied)
    ));
    assert_eq!(owner(&mut k, &c, 21), Decision::Owner(5));
}

#[cfg(feature = "resources")]
#[test]
fn handoff_pins_same_host_replica_and_rechecks_service_permission() {
    use crate::access::{Principal, Rule};
    let k = setup(":memory:");
    let ctx = context("read");
    let target = Registration {
        project: 1,
        replica: 2,
        host: 21,
        node: "tokyo".into(),
        generation: 3,
        service_key: "preview".into(),
        version: 7,
        until: 170,
    };
    let other = Registration {
        replica: 3,
        service_key: "publish".into(),
        ..target.clone()
    };
    let r = reference(&k, &ctx, 2);
    let selected = k.select(&ctx, &r, &target).unwrap();
    let who = Principal {
        source: "local",
        agent: "editor",
    };
    let read = |now, reg: &Registration, grant: &str| {
        let keys = [grant.to_string()];
        k.recheck_read(
            &Context { now, ..ctx.clone() },
            &selected,
            reg,
            ReadCheck {
                principal: who,
                rule: Rule {
                    principal: who,
                    node: "tokyo",
                    version: 8,
                    expires: Some(160),
                },
                floor: 8,
                granted: &keys,
            },
        )
    };
    assert!(k.select(&ctx, &r, &other).is_err());
    read(100, &target, "preview").unwrap();
    assert!(matches!(read(100, &target, "publish"), Err(Fault::Denied)));
    assert!(matches!(read(100, &other, "publish"), Err(Fault::Stale)));
    assert!(matches!(
        read(
            100,
            &Registration {
                generation: 4,
                ..target.clone()
            },
            "preview"
        ),
        Err(Fault::Stale)
    ));
    assert!(matches!(read(160, &target, "preview"), Err(Fault::Denied)));
    assert!(matches!(read(170, &target, "preview"), Err(Fault::Stale)));
}

#[test]
fn disagreement_blocks_automatic_correction_across_restart() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("dispute.sqlite");
    let mut k = setup(&path);
    let c = context("edit");
    let bad = Fact::link(27, 1, Kind::Builds, 30);
    put(&mut k, &c, vec![bad.clone()]).unwrap();
    let remove = Observation {
        record: Edit::Remove(bad.key()),
        observed: 110,
        until: 170,
        source: "register".into(),
    };
    k.observe(&remove, 120).unwrap();
    assert!(matches!(
        k.observe(
            &Observation {
                record: Edit::Put(bad.clone()),
                source: "service".into(),
                ..remove.clone()
            },
            120
        ),
        Err(Fault::Conflict)
    ));
    drop(k);
    let mut k = Kernel::open(path).unwrap();
    let r = Context { now: 120, ..c };
    assert_eq!(k.review(&r).unwrap().findings[0].verdict, Verdict::Disputed);
    assert!(k.reconcile(&r, &bad.key()).unwrap().is_none());
    k.observe(
        &Observation {
            observed: 115,
            ..remove
        },
        120,
    )
    .unwrap();
    assert!(k.reconcile(&r, &bad.key()).unwrap().is_some());
}

#[test]
fn request_json_binds_host_identity_and_refuses_admin_commands() {
    let mut k = setup(":memory:");
    let c = context("wire");
    for q in [
        json!({"install":host("intruder")}),
        json!({"read":{"op":"overview","limit":1,"subject":"intruder"}}),
        json!({"confirm":{}}),
        json!({"read":{"op":"search","term":"device","limit":0}}),
    ] {
        assert_eq!(
            k.exchange(&c, &serde_json::to_vec(&q).unwrap()),
            json!({"error":"invalid_request"})
        )
    }
    let mut r = json!({"read":{"op":"search","term":"device","limit":1}});
    let mut found = vec![];
    loop {
        let reply = k.exchange(&c, &serde_json::to_vec(&r).unwrap());
        let body = &reply["answer"];
        found.push(body["nodes"][0]["id"].as_u64().unwrap());
        if body["after"].is_null() {
            break;
        }
        r["read"]["after"] = body["after"].clone();
        assert!(found.len() < 10);
    }
    assert_eq!(found, [20, 21, 30, 32]);
    assert_eq!(k.journal(&c).unwrap().actions.len(), 4);
}

#[test]
fn planes_and_layer_moves_are_views_of_one_identity() {
    let mut k = setup(":memory:");
    let c = context("plane");
    let at = k.stamp(&c).unwrap();
    let page = |k: &mut Kernel, plane| {
        k.query(
            &c,
            Query::Plane {
                plane,
                after: None,
                limit: 100,
            },
        )
        .unwrap()
    };
    let concepts = page(&mut k, Plane::Concepts);
    assert_eq!(ids(&concepts), [6, 7]);
    assert_eq!(concepts.facts.len(), 1);
    assert_eq!(concepts.facts[0].fact.key(), Key::Link(11));
    let devices = page(&mut k, Plane::Layer("devices".into()));
    let services = page(&mut k, Plane::Layer("services".into()));
    assert_eq!(ids(&devices), [21]);
    assert_eq!(devices.reference(21), services.reference(21));
    let entity = page(&mut k, Plane::Entities);
    assert_eq!(entity.nodes.len(), 10);
    assert_eq!(entity.facts.len(), 8);
    assert_eq!(entity.reference(21), devices.reference(21));
    let first = k
        .query(
            &c,
            Query::Overview {
                limit: 64,
                after: None,
            },
        )
        .unwrap();
    assert!(!ids(&first).contains(&2));
    let p = Policy::reader("only", 1, 1, 200, [2]);
    k.install(&p).unwrap();
    let a = k
        .query(
            &Context {
                subject: "only",
                ..c.clone()
            },
            Query::Overview {
                limit: 64,
                after: None,
            },
        )
        .unwrap();
    assert_eq!(ids(&a), [2]);
    assert_eq!(k.stamp(&c).unwrap(), at);
}

#[test]
fn wide_impact_skips_expired_and_invisible_rows_across_pages() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("wide.sqlite");
    let mut k = setup(&path);
    let c = context("fanout");
    let mut items = Vec::new();
    for id in 100..=800 {
        items.push(from(id, "service"));
        items.push(Fact::Link {
            id,
            source: id,
            kind: Kind::Requires,
            target: 30,
            until: (id < 400).then_some(110),
        });
    }
    let at = put(&mut k, &c, items).unwrap();
    k.attest_coverage(30, at.revision, 100, 125, "checked")
        .unwrap();
    k.install(&Policy {
        relations: Some((100..400).chain([400, 800]).collect()),
        ..Policy::reader("guest", 1, 1, 200, (100..=800).chain([30]))
    })
    .unwrap();
    let check = |k: &mut Kernel, c: &Context<'_>, scans, output| {
        k.query(
            c,
            Query::Impact {
                object: reference(k, c, 30),
                budget: Budget { scans, output },
            },
        )
        .unwrap()
    };
    let now = Context { now: 110, ..c };
    let guest = Context {
        subject: "guest",
        ..now.clone()
    };
    for mapped in [false, true] {
        if mapped {
            k.checkpoint().unwrap();
            k = Kernel::open(&path).unwrap();
        }
        for (scans, output) in [(1, 32), (32, 1)] {
            let cut = check(&mut k, &guest, scans, output);
            assert_eq!(ids(&cut), [30, 400]);
            assert_eq!((cut.scanned, cut.facts.len(), cut.truncated), (1, 1, true));
            assert_eq!(cut.decision, Some(Decision::Affected));
            assert_eq!(cut.coverage_complete, Some(false));
        }
        let scoped = check(&mut k, &guest, 2, 2);
        assert_eq!(ids(&scoped), [30, 400, 800]);
        assert_eq!((scoped.scanned, scoped.truncated), (2, false));
        assert_eq!(scoped.coverage_complete, Some(false));
        assert!(scoped.coverage.is_none());
        let full = check(&mut k, &now, 401, 401);
        assert_eq!((full.scanned, full.truncated), (401, false));
        assert_eq!(full.coverage_complete, Some(true));
        assert_eq!(full.coverage.as_deref(), Some("checked"));
        assert_eq!(full.until, 125);
        let late = check(
            &mut k,
            &Context {
                now: 125,
                ..now.clone()
            },
            401,
            401,
        );
        assert_eq!(late.decision, Some(Decision::Affected));
        assert_eq!(late.coverage_complete, Some(false));
    }
}

#[test]
fn continuations_are_one_time_and_expire_with_their_path() {
    let mut k = setup(":memory:");
    let ctx = context("pages");
    put(
        &mut k,
        &ctx,
        vec![
            Fact::Link {
                id: 55,
                source: 20,
                kind: Kind::Requires,
                target: 21,
                until: Some(110),
            },
            Fact::link(56, 20, Kind::Requires, 30),
            Fact::link(57, 20, Kind::Requires, 31),
        ],
    )
    .unwrap();
    let first = k
        .query(
            &ctx,
            walk(&k, &ctx, 20, &[(Direction::Outgoing, Kind::Requires)], 1),
        )
        .unwrap();
    assert_eq!(first.until, 110);
    let resume = |cursor| Query::Resume {
        cursor,
        budget: Budget {
            scans: 1,
            output: 1,
        },
    };
    let one = resume(first.cursor.unwrap());
    assert!(matches!(
        k.query(&context("different"), one.clone()),
        Err(Fault::Stale)
    ));
    let second = k
        .query(
            &Context {
                now: 105,
                ..ctx.clone()
            },
            one.clone(),
        )
        .unwrap();
    assert_eq!(ids(&second), [30]);
    assert_eq!(second.until, 110);
    assert!(matches!(k.query(&ctx, one), Err(Fault::Stale)));
    let two = resume(second.cursor.unwrap());
    assert!(matches!(k.query(&ctx, two.clone()), Err(Fault::Stale)));
    assert!(matches!(
        k.query(&Context { now: 110, ..ctx }, two),
        Err(Fault::Stale)
    ));
}

#[test]
fn filters_use_only_visible_candidates_and_preserve_unknowns() {
    let mut k = setup(":memory:");
    let c = context("filter");
    let memory = |object, unit: &str, n| Fact::Attribute {
        object,
        field: "memory".into(),
        unit: Some(unit.into()),
        value: json!(n),
    };
    let def = |object, unit: &str| Fact::Define {
        object,
        field: "memory".into(),
        definition: Definition {
            format: DataType::Number,
            meaning: "physical".into(),
            unit: Some(unit.into()),
            required: true,
        },
    };
    let at = put(
        &mut k,
        &c,
        vec![
            def(6, "GB"),
            memory(21, "GB", 64),
            memory(32, "GB", 32),
            memory(30, "GiB", 128),
            Fact::Attribute {
                object: 21,
                field: "available".into(),
                value: json!(true),
                unit: None,
            },
            Fact::Attribute {
                object: 20,
                field: "available".into(),
                value: json!(false),
                unit: None,
            },
        ],
    )
    .unwrap();
    let conditions = vec![
        Condition {
            field: "memory".into(),
            unit: Some("GB".into()),
            test: Test::AtLeast(64),
        },
        Condition {
            field: "available".into(),
            unit: None,
            test: Test::Equals(json!(true)),
        },
    ];
    let filter = |at| Query::Filter {
        at,
        candidates: vec![20, 21, 21, 30, 32],
        conditions: conditions.clone(),
    };
    let a = k.query(&c, filter(at.clone())).unwrap();
    assert_eq!(ids(&a), [21]);
    assert_eq!(a.unknown, [30]);
    assert_eq!(a.scanned, 4);
    let new_at = put(&mut k, &c, vec![def(7, "GiB")]).unwrap();
    assert!(matches!(k.query(&c, filter(at)), Err(Fault::Stale)));
    let a = k.query(&c, filter(new_at)).unwrap();
    assert!(a.nodes.is_empty());
    assert_eq!(a.unknown, [21, 30]);
    let guest = Context {
        subject: "reader",
        ..c
    };
    let p = Policy::reader("reader", 1, 1, 500, [20, 21, 30]);
    k.install(&p).unwrap();
    assert!(matches!(
        k.query(&guest, filter(k.stamp(&guest).unwrap())),
        Err(Fault::Denied)
    ));
    k.install(&Policy {
        fields: None,
        version: 2,
        ..p
    })
    .unwrap();
    assert!(matches!(
        k.query(&guest, filter(k.stamp(&guest).unwrap())),
        Err(Fault::Denied)
    ));
}

fn level(key: &str, parents: &[&str]) -> Fact {
    Fact::Level {
        level: Level {
            id: key.into(),
            name: format!("plane {key}"),
            description: "private catalog".into(),
            parents: parents.iter().map(|s| s.to_string()).collect(),
            order: 0,
        },
    }
}
fn project(k: &Kernel, c: &Context<'_>, id: Id, folded: &[Id]) -> Scene {
    k.project(
        c,
        &Projection {
            focus: reference(k, c, id),
            depth: 6,
            folded: folded.iter().copied().collect(),
            budget: Budget {
                scans: 80,
                output: 80,
            },
        },
    )
    .unwrap()
}

#[test]
fn levels_are_an_atomic_dag_independent_of_object_identity() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("layers.sqlite");
    let c = context("levels");
    let mut k = setup(&path);
    let at = put(
        &mut k,
        &c,
        vec![
            level("devices", &["sites", "services"]),
            level("sites", &["org"]),
            level("services", &["projects"]),
            level("projects", &["org"]),
            level("org", &[]),
        ],
    )
    .unwrap();
    let s = project(&k, &c, 21, &[]);
    assert_eq!(
        s.levels.iter().map(|l| l.depth).collect::<Vec<_>>(),
        [0, 1, 1, 2, 3]
    );
    assert_eq!(s.view.nodes.iter().filter(|n| n.id == 21).count(), 1);
    assert!(
        s.view
            .facts
            .iter()
            .any(|d| d.fact == Fact::link(9, 21, Kind::ConceptOf, 6))
    );
    assert!(matches!(
        put(&mut k, &c, vec![level("org", &["devices"])]),
        Err(Fault::Invalid("level cycle"))
    ));
    assert!(put(&mut k, &c, vec![level("x", &["missing"])]).is_err());
    let drop_level = Edit::Remove(Key::Level("devices".into()));
    let mut b = Batch {
        at: at.clone(),
        evidence: "reorganize".into(),
        changes: vec![drop_level],
    };
    assert!(k.apply(&c, &b).is_err());
    assert_eq!(k.stamp(&c).unwrap(), at);
    b.changes
        .push(Edit::Remove(Key::Layer(21, "devices".into())));
    b.changes.push(Edit::Put(level("services", &["sites"])));
    k.apply(&c, &b).unwrap();
    k.checkpoint().unwrap();
    drop(k);
    let k = Kernel::open(path).unwrap();
    assert_eq!(k.levels(&c).unwrap().1.len(), 4);
    let s = project(&k, &c, 21, &[]);
    assert_eq!(s.view.nodes[0].layers, ["services"]);
    assert_eq!(s.levels.last().unwrap().level.parents, ["sites"]);
    assert!(
        s.view
            .facts
            .iter()
            .any(|d| d.fact == Fact::link(3, 2, Kind::HostedOn, 21))
    );
}

#[test]
fn projection_folds_only_members_and_keeps_visible_exceptions() {
    let mut k = setup(":memory:");
    let c = context("projection");
    let before = put(
        &mut k,
        &c,
        vec![
            level("sites", &[]),
            level("devices", &["sites"]),
            Fact::link(56, 1, Kind::Requires, 20),
            Fact::link(57, 31, Kind::Owner, 21),
        ],
    )
    .unwrap();
    let folded = project(&k, &c, 1, &[4]);
    let nodes = ids(&folded.view);
    assert!(!nodes.contains(&20) && nodes.contains(&21));
    assert!(
        !folded
            .view
            .facts
            .iter()
            .any(|d| d.fact.objects().contains(&20))
    );
    assert_eq!(folded.bundles.len(), 1);
    assert_eq!((folded.bundles[0].source, folded.bundles[0].target), (1, 4));
    let expanded = project(&k, &c, 1, &[]);
    assert!(ids(&expanded.view).contains(&20));
    assert_eq!(k.stamp(&c).unwrap(), before);
    let p = Policy {
        relations: Some([1, 3, 7, 9].into()),
        ..Policy::reader("limited", 1, 1, 200, [1, 2, 21, 6])
    };
    k.install(&p).unwrap();
    let r = Context {
        subject: "limited",
        ..c.clone()
    };
    let limited = project(&k, &r, 1, &[4]);
    assert_eq!(ids(&limited.view), [1, 2, 21, 6]);
    let text = serde_json::to_string(&limited).unwrap();
    for secret in ["sites", "private catalog", "overseas", "replica-3", "l1"] {
        assert!(!text.contains(secret));
    }
    assert!(limited.folded.is_empty());
    assert!(matches!(k.levels(&r), Err(Fault::Denied)));
    let short = k
        .project(
            &c,
            &Projection {
                focus: reference(&k, &c, 1),
                depth: 3,
                folded: Default::default(),
                budget: Budget {
                    scans: 1,
                    output: 1,
                },
            },
        )
        .unwrap();
    assert!(short.view.truncated);
    assert_eq!(short.view.facts.len(), 1);
    let old = reference(&k, &r, 1);
    k.install(&Policy { version: 2, ..p }).unwrap();
    assert!(matches!(
        k.project(
            &r,
            &Projection {
                focus: old,
                depth: 1,
                folded: Default::default(),
                budget: Budget {
                    scans: 1,
                    output: 1
                }
            }
        ),
        Err(Fault::Stale)
    ));
}

#[test]
fn impact_preview_cannot_certify_or_publish_a_hypothetical_graph() {
    let mut k = setup(":memory:");
    let c = context("simulate");
    let object = reference(&k, &c, 21);
    k.attest_coverage(21, object.at.revision, 100, 150, "coverage")
        .unwrap();
    let b = Batch {
        at: object.at.clone(),
        evidence: "what-if".into(),
        changes: vec![Edit::Remove(Key::Link(3)), Edit::Remove(Key::Link(4))],
    };
    let comparison = k
        .simulate(
            &c,
            &b,
            &Question::Impact {
                object: object.clone(),
                budget: Budget {
                    scans: 8,
                    output: 8,
                },
            },
        )
        .unwrap();
    assert_eq!(comparison.before.decision, Some(Decision::Affected));
    assert_eq!(comparison.before.coverage_complete, Some(true));
    assert_eq!(comparison.after.decision, Some(Decision::Unknown));
    assert_eq!(comparison.after.coverage_complete, Some(false));
    assert!(comparison.needs_confirmation);
    assert_eq!(k.stamp(&c).unwrap(), object.at);
    assert!(k.journal(&c).unwrap().actions.is_empty());
    let b = Batch {
        changes: vec![Edit::Put(Fact::link(100, 31, Kind::Owner, 21))],
        ..b
    };
    let comparison = k.simulate(&c, &b, &Question::Owner { object }).unwrap();
    assert_eq!(comparison.before.decision, Some(Decision::Owner(5)));
    assert_eq!(comparison.after.decision, Some(Decision::Owner(31)));
    assert_eq!(owner(&mut k, &c, 21), Decision::Owner(5));
}

fn feed(ids: std::ops::RangeInclusive<Id>, sequence: i64) -> Inventory {
    let assets = ids
        .map(|id| Asset {
            id,
            kind: "device".into(),
            name: format!("Tokyo {id}"),
            collections: vec!["overseas".into()],
            categories: Some(vec!["Rental".into()]),
            properties: vec![Property {
                field: "cost".into(),
                definition: Definition {
                    meaning: "monthly charge".into(),
                    format: DataType::Number,
                    unit: Some("JPY".into()),
                    required: true,
                },
                value: (id != 105).then(|| json!(id)),
            }],
        })
        .collect();
    Inventory {
        source: "authorized".into(),
        sequence,
        observed: 90 + sequence,
        until: 150,
        assets,
        links: vec![],
    }
}
fn define_cost(_: &Brief) -> Outcome<Advice> {
    Ok(Advice::Define {
        name: "Rental".into(),
        reason: "share billing definition".into(),
        check: "missing bill remains unknown".into(),
    })
}

#[cfg(feature = "resources")]
#[test]
fn host_failure_rolls_back_the_graph_and_task_log() {
    let mut k = setup(":memory:");
    let c = context("host");
    let batch = Batch {
        at: k.stamp(&c).unwrap(),
        evidence: "inventory".into(),
        changes: vec![Edit::Put(from(100, "device"))],
    };
    assert!(matches!(
        k.commit_with(&c, &batch, false, |tx| {
            tx.execute("CREATE TABLE host_record(id INTEGER)", [])?;
            Err(Fault::Conflict)
        }),
        Err(Fault::Conflict)
    ));
    assert_eq!(k.stamp(&c).unwrap(), batch.at);
    assert!(k.journal(&c).unwrap().operations.is_empty());
    // A retry can create the same row and reuse the original graph revision.
    k.commit_with(&c, &batch, false, |tx| {
        tx.execute("CREATE TABLE host_record(id INTEGER)", [])?;
        Ok(())
    })
    .unwrap();
    assert_eq!(details(&mut k, &c, 100).nodes[0].id, 100);
    assert!(matches!(
        k.commit_with(&c, &batch, true, |_| panic!("stale")),
        Err(Fault::Stale)
    ));
}

#[test]
fn inventory_without_aliases_agrees_with_an_existing_name() {
    let mut k = setup(":memory:");
    let c = context("registry");
    let object = Fact::Object {
        id: 100,
        class: Class::Entity("device".into()),
        name: "Tokyo 100".into(),
        aliases: vec!["edge-100".into()],
    };
    put(&mut k, &c, vec![object]).unwrap();
    for seq in 1..=2 {
        let report = k.discover(&c, &feed(100..=100, seq)).unwrap();
        assert!(!report.retained.contains(&Key::Object(100)));
    }
    let result = k
        .query(
            &c,
            Query::Search {
                term: "edge-100".into(),
                after: None,
                limit: 1,
            },
        )
        .unwrap();
    assert_eq!(ids(&result), [100]);
}

#[test]
fn discovery_and_governance_are_incremental_and_preserve_manual_exceptions() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("auto.sqlite");
    let mut k = Kernel::open(&path).unwrap();
    k.install(&host("editor")).unwrap();
    let c = context("registry");
    let first = feed(100..=103, 1);
    let at = k.discover(&c, &first).unwrap().at;
    assert!(k.discover(&c, &first).unwrap().duplicate);
    assert_eq!(k.stamp(&c).unwrap(), at);
    assert_eq!(
        k.govern(&c, Limits::default(), || 100, &mut define_cost)
            .unwrap()
            .calls,
        0
    );
    assert!(matches!(
        k.discover(&c, &feed(100..=104, 1)),
        Err(Fault::Conflict)
    ));
    k.discover(&c, &feed(104..=104, 2)).unwrap();
    assert!(matches!(k.discover(&c, &first), Err(Fault::Stale)));
    assert_eq!(
        k.govern(
            &c,
            Limits {
                calls: 0,
                ..Limits::default()
            },
            || 100,
            &mut define_cost
        )
        .unwrap()
        .pending,
        1
    );
    let mut inspect = |brief: &Brief| -> Outcome<Advice> {
        assert_eq!(brief.topic.distinct, 5);
        if let Some(extra) = &brief.inspection {
            assert_eq!(extra.fields, ["cost"]);
            define_cost(brief)
        } else {
            Ok(Advice::Inspect { object: 100 })
        }
    };
    let report = k
        .govern(&c, Limits::default(), || 100, &mut inspect)
        .unwrap();
    assert_eq!(report.calls, 2);
    let concept = report.outcomes[0].concept.unwrap();
    let a = details(&mut k, &c, 100);
    assert_eq!(a.fields["cost"].definitions.len(), 1);
    let association = a
        .facts
        .iter()
        .find(|f| {
            matches!(
                f.fact,
                Fact::Link {
                    kind: Kind::ConceptOf,
                    ..
                }
            )
        })
        .unwrap()
        .fact
        .key();
    let b = Batch {
        at: k.stamp(&c).unwrap(),
        evidence: "exception".into(),
        changes: vec![
            Edit::Remove(association),
            Edit::Put(Fact::Attribute {
                object: 100,
                field: "cost".into(),
                unit: Some("JPY".into()),
                value: json!(777),
            }),
        ],
    };
    k.apply(&c, &b).unwrap();
    k.checkpoint().unwrap();
    drop(k);
    let mut k = Kernel::open(&path).unwrap();
    let refresh = k.discover(&c, &feed(100..=105, 3)).unwrap();
    assert!(
        refresh
            .retained
            .contains(&Key::Attribute(100, "cost".into()))
    );
    let report = k
        .govern(&c, Limits::default(), || 100, &mut define_cost)
        .unwrap();
    assert_eq!(report.calls, 0);
    assert_eq!(report.outcomes[0].concept, Some(concept));
    assert_eq!(report.outcomes[0].result, "manual_exception");
    let new = details(&mut k, &c, 105);
    assert_eq!(new.fields["cost"].definitions.len(), 1);
    assert!(new.fields["cost"].value.is_none());
    let old = details(&mut k, &c, 100);
    assert!(old.fields["cost"].definitions.is_empty());
    assert!(
        matches!(&old.fields["cost"].value.as_ref().unwrap().fact,Fact::Attribute{value,..} if value==777)
    );
    assert_eq!(
        k.govern(&c, Limits::default(), || 100, &mut define_cost)
            .unwrap()
            .pending,
        0
    );
}

#[test]
fn governance_rechecks_evidence_and_never_takes_commands_from_the_model() {
    let mut k = setup(":memory:");
    let c = context("curate");
    let mut invalid = feed(100..=104, 1);
    invalid.links.push(Fact::link(99, 1, Kind::Owner, 21));
    let before = k.stamp(&c).unwrap();
    assert!(k.discover(&c, &invalid).is_err());
    assert_eq!(k.stamp(&c).unwrap(), before);
    let inv = feed(100..=104, 1);
    k.discover(&c, &inv).unwrap();
    let before = k.stamp(&c).unwrap();
    assert!(matches!(
        k.govern(&c, Limits::default(), || 100, &mut |_: &Brief| Ok(
            Advice::Inspect { object: 21 }
        )),
        Err(Fault::Denied)
    ));
    assert!(matches!(
        k.govern(&c, Limits::default(), || 100, &mut |_: &Brief| Ok(
            Advice::Reuse {
                id: 6,
                reason: "guess".into()
            }
        )),
        Err(Fault::Denied)
    ));
    let mut ticks = [100, 151].into_iter();
    assert!(matches!(
        k.govern(
            &c,
            Limits::default(),
            || ticks.next().unwrap(),
            &mut define_cost
        ),
        Err(Fault::Stale)
    ));
    assert_eq!(k.stamp(&c).unwrap(), before);
    assert!(
        k.discover(
            &c,
            &Inventory {
                source: "other".into(),
                ..inv
            }
        )
        .is_err()
    );
    assert!(
        serde_json::from_str::<Advice>(r#"{"action":"defer","reason":"wait","apply":{}}"#).is_err()
    );
    let r = k
        .govern(
            &Context {
                now: 155,
                ..c.clone()
            },
            Limits::default(),
            || 155,
            &mut define_cost,
        )
        .unwrap();
    assert_eq!(r.calls, 0);
    k.install(&Policy {
        audit: false,
        ..host("front")
    })
    .unwrap();
    let front = Context {
        subject: "front",
        ..c
    };
    assert!(matches!(
        k.discover(&front, &feed(110..=117, 3)),
        Err(Fault::Denied)
    ));
    assert!(matches!(
        k.govern(&front, Limits::default(), || 100, &mut define_cost),
        Err(Fault::Denied)
    ));
}

#[test]
fn ending_a_task_repairs_only_current_evidence_and_reversal_checks_history() {
    let mut k = setup(":memory:");
    let c = context("q2");
    let wrong = Fact::link(45, 1, Kind::Builds, 30);
    put(&mut k, &c, vec![wrong.clone()]).unwrap();
    let receipt = Receipt {
        request: "q2".into(),
        initiator: 31,
        relay: Some(30),
        executor: 21,
        observed: 99,
        inspected: vec![Key::Link(45), Key::Link(46)],
    };
    assert!(k.receipt(&c, receipt.clone()).unwrap());
    assert!(!k.receipt(&c, receipt).unwrap());
    k.observe(
        &Observation {
            record: Edit::Remove(wrong.key()),
            source: "origin".into(),
            observed: 101,
            until: 120,
        },
        102,
    )
    .unwrap();
    let r = Context {
        now: 102,
        ..c.clone()
    };
    let fix = k.finish_task(&r).unwrap();
    assert_eq!(fix.corrected, [wrong.key()]);
    assert_eq!(fix.review.findings[1].verdict, Verdict::MissingEvidence);
    assert!(k.finish_task(&r).unwrap().corrected.is_empty());
    let h = k.journal(&r).unwrap();
    assert_eq!(
        h.actions
            .iter()
            .filter(|v| matches!(v.event, Event::Execution(_)))
            .count(),
        1
    );
    let reassigned = put(&mut k, &c, vec![Fact::link(47, 31, Kind::Owner, 21)]).unwrap();
    let undo = k.reversal(&c, reassigned.revision).unwrap();
    k.apply(&c, &undo).unwrap();
    assert_eq!(owner(&mut k, &c, 21), Decision::Owner(5));
    assert!(matches!(
        k.reversal(&c, reassigned.revision),
        Err(Fault::Stale)
    ));
}

#[test]
fn refreshed_readings_expire_and_cannot_take_over_manual_data() {
    let mut k = setup(":memory:");
    let c = context("update");
    k.discover(&c, &feed(100..=104, 1)).unwrap();
    k.govern(&c, Limits::default(), || 100, &mut define_cost)
        .unwrap();
    let fresh = details(&mut k, &c, 100);
    assert_eq!(fresh.until, 150);
    assert_eq!(fresh.fields["cost"].value.as_ref().unwrap().observed, 91);
    let later = Context {
        now: 150,
        ..c.clone()
    };
    let expired = details(&mut k, &later, 100);
    assert!(expired.fields["cost"].value.is_none());
    assert_eq!(expired.fields["cost"].valid_until, Some(150));
    let candidates = |at| Query::Filter {
        at,
        candidates: vec![100],
        conditions: vec![Condition {
            field: "cost".into(),
            unit: Some("JPY".into()),
            test: Test::AtLeast(1),
        }],
    };
    assert_eq!(
        k.query(&later, candidates(expired.at)).unwrap().unknown,
        [100]
    );
    let mut refresh = feed(100..=100, 2);
    refresh.observed = 149;
    refresh.until = 250;
    k.discover(&later, &refresh).unwrap();
    assert_eq!(details(&mut k, &later, 100).until, 250);
    assert_eq!(
        ids(&k
            .query(&later, candidates(k.stamp(&later).unwrap()))
            .unwrap()),
        [100]
    );
    refresh.sequence += 1;
    refresh.assets[0].properties[0].value = Some(json!(300));
    assert!(matches!(k.discover(&later, &refresh), Err(Fault::Conflict)));
    refresh.observed = 150;
    refresh.assets[0].properties[0].value = None;
    k.discover(&later, &refresh).unwrap();
    assert!(details(&mut k, &later, 100).fields["cost"].value.is_none());
    let current = Context { now: 160, ..later };
    refresh.observed = 155;
    refresh.sequence += 1;
    refresh.assets[0].properties[0].value = Some(json!(150));
    k.discover(&current, &refresh).unwrap();
    assert!(
        details(&mut k, &current, 100).fields["cost"]
            .value
            .is_some()
    );
    put(
        &mut k,
        &current,
        vec![Fact::Attribute {
            object: 100,
            field: "cost".into(),
            unit: Some("JPY".into()),
            value: json!(999),
        }],
    )
    .unwrap();
    let after = Context {
        now: 260,
        ..current
    };
    let manual = details(&mut k, &after, 100);
    assert!(manual.fields["cost"].valid_until.is_none());
    assert!(manual.fields["cost"].value.is_some());
}

#[test]
fn schema_drift_retires_only_generated_membership_and_can_return() {
    let mut k = setup(":memory:");
    let c = context("drift");
    k.discover(&c, &feed(100..=104, 1)).unwrap();
    k.govern(&c, Limits::default(), || 100, &mut define_cost)
        .unwrap();
    let old = details(&mut k, &c, 100);
    let manual = details(&mut k, &c, 101).facts[0].fact.clone();
    put(&mut k, &c, vec![manual.clone()]).unwrap();
    let mut replacement = feed(100..=101, 2);
    for asset in &mut replacement.assets {
        asset.properties[0].definition.unit = Some("USD".into());
    }
    let report = k.discover(&c, &replacement).unwrap();
    assert!(report.retained.contains(&manual.key()));
    assert_eq!(details(&mut k, &c, 100).nodes.len(), 1);
    assert!(details(&mut k, &c, 101).fields["cost"].conflict);
    k.govern(&c, Limits::default(), || 100, &mut define_cost)
        .unwrap();
    k.discover(&c, &feed(100..=100, 3)).unwrap();
    k.govern(&c, Limits::default(), || 100, &mut define_cost)
        .unwrap();
    assert_eq!(ids(&details(&mut k, &c, 100)), ids(&old));
    assert!(details(&mut k, &c, 101).fields["cost"].conflict);
}

struct PlacementTest(&'static str);
impl Curator for PlacementTest {
    fn consider(&mut self, brief: &Brief) -> Outcome<Advice> {
        define_cost(brief)
    }
    fn place(&mut self, b: &PlacementBrief) -> Outcome<PlacementAdvice> {
        assert_eq!(b.resource.kind, "proxy");
        assert_eq!(b.layers.len(), 1);
        assert_eq!(b.layers[0].id, "services");
        assert!(b.peers.iter().all(|p| p.resource.kind == "service"));
        Ok(PlacementAdvice::Place {
            layer: self.0.into(),
            peer: 101,
        })
    }
}
fn placement_feed() -> Inventory {
    let mut inv = feed(100..=104, 1);
    for (a, kind) in inv
        .assets
        .iter_mut()
        .zip(["device", "service", "database", "proxy", "project"])
    {
        a.kind = kind.into();
        a.collections.clear();
        a.properties.clear();
    }
    inv.links = vec![
        Fact::link(220, 101, Kind::HostedOn, 100),
        Fact::link(221, 102, Kind::HostedOn, 100),
        Fact::link(222, 103, Kind::HostedOn, 100),
        Fact::link(223, 104, Kind::Requires, 101),
    ];
    inv
}
#[test]
fn uncertain_roles_wait_for_evidence_without_repeated_calls() {
    let mut k = setup(":memory:");
    let c = context("roles");
    let mut inv = placement_feed();
    k.discover(&c, &inv).unwrap();
    let mut curator = PlacementTest("services");
    let r = k
        .govern(&c, Limits::default(), || 100, &mut curator)
        .unwrap();
    assert_eq!(r.calls, 0);
    assert_eq!(r.placements[0].result, "unknown");
    assert_eq!(details(&mut k, &c, 103).nodes[0].layers, ["resources"]);
    assert!(
        k.govern(&c, Limits::default(), || 100, &mut curator)
            .unwrap()
            .placements
            .is_empty()
    );
    inv.sequence += 1;
    inv.observed += 1;
    inv.links.push(Fact::link(224, 104, Kind::Requires, 103));
    k.discover(&c, &inv).unwrap();
    let before = k.stamp(&c).unwrap();
    assert!(matches!(
        k.govern(
            &c,
            Limits::default(),
            || 100,
            &mut PlacementTest("organization")
        ),
        Err(Fault::Denied)
    ));
    assert_eq!(k.stamp(&c).unwrap(), before);
    let r = k
        .govern(&c, Limits::default(), || 100, &mut curator)
        .unwrap();
    assert_eq!(r.calls, 1);
    assert_eq!(r.placements[0].layer.as_deref(), Some("services"));
    assert_eq!(details(&mut k, &c, 103).nodes[0].layers, ["services"]);
    inv.sequence += 1;
    inv.observed += 1;
    assert_eq!(k.discover(&c, &inv).unwrap().applied, 0);
    assert_eq!(
        k.govern(&c, Limits::default(), || 100, &mut curator)
            .unwrap()
            .calls,
        0
    );
    assert_eq!(details(&mut k, &c, 103).nodes[0].layers, ["services"]);
    let projected = project(&k, &c, 103, &[]);
    assert_eq!(projected.view.facts.len(), 5);
}

#[test]
fn organization_respects_user_placement_and_inference_expiry() {
    let mut k = setup(":memory:");
    let c = context("placements");
    let mut inv = placement_feed();
    inv.links.push(Fact::Link {
        id: 224,
        source: 104,
        target: 103,
        kind: Kind::Requires,
        until: Some(110),
    });
    k.discover(&c, &inv).unwrap();
    let mut times = [100, 110].into_iter();
    let mut curator = PlacementTest("services");
    assert!(matches!(
        k.govern(
            &c,
            Limits::default(),
            || times.next().unwrap(),
            &mut curator
        ),
        Err(Fault::Stale)
    ));
    put(
        &mut k,
        &c,
        vec![Fact::Layer {
            object: 103,
            layer: "data".into(),
        }],
    )
    .unwrap();
    let r = k
        .govern(&c, Limits::default(), || 100, &mut curator)
        .unwrap();
    assert_eq!(r.calls, 0);
    assert!(r.placements[0].note.contains("人工"));
    assert_eq!(
        details(&mut k, &c, 103).nodes[0].layers,
        ["data", "resources"]
    );
}

#[test]
fn projection_closes_the_last_ring_without_introducing_another_object() {
    let mut k = setup(":memory:");
    let c = context("ring");
    let at = put(
        &mut k,
        &c,
        vec![
            Fact::object(100, Class::Entity("service".into()), "A"),
            Fact::object(101, Class::Entity("service".into()), "B"),
            Fact::object(102, Class::Entity("service".into()), "C"),
            Fact::object(103, Class::Entity("service".into()), "D"),
            Fact::link(200, 100, Kind::Requires, 101),
            Fact::link(201, 100, Kind::Requires, 102),
            Fact::link(202, 101, Kind::Requires, 102),
            Fact::link(203, 102, Kind::Requires, 103),
        ],
    )
    .unwrap();
    let mut projection = Projection {
        focus: Reference { at, id: 100 },
        depth: 1,
        folded: Default::default(),
        budget: Budget {
            scans: 20,
            output: 20,
        },
    };
    let scene = k.project(&c, &projection).unwrap();
    assert_eq!(ids(&scene.view), [100, 101, 102]);
    assert_eq!(scene.view.facts.len(), 3);
    assert!(!scene.view.truncated);
    projection.budget.scans = 2;
    let partial = k.project(&c, &projection).unwrap();
    assert!(partial.view.truncated);
    assert_eq!(partial.view.facts.len(), 2);
    projection.depth = 0;
    assert_eq!(ids(&k.project(&c, &projection).unwrap().view), [100]);
}

#[test]
fn missing_readings_have_no_value_and_do_not_disclose_restricted_fields() {
    let mut k = setup(":memory:");
    let c = context("unknown");
    let mut inv = feed(105..=105, 1);
    let mut collision = inv.clone();
    collision.assets[0].id = 21;
    let at = k.stamp(&c).unwrap();
    assert!(matches!(k.discover(&c, &collision), Err(Fault::Conflict)));
    assert_eq!(at, k.stamp(&c).unwrap());
    k.discover(&c, &inv).unwrap();
    assert!(details(&mut k, &c, 105).fields["cost"].value.is_none());
    let guest = Context {
        subject: "guest",
        ..c.clone()
    };
    k.install(&Policy::reader("guest", 1, 1, 900, [105]))
        .unwrap();
    let answer = k
        .query(
            &guest,
            Query::Details {
                object: reference(&k, &guest, 105),
                wiki: false,
            },
        )
        .unwrap();
    assert!(answer.fields.is_empty());
    inv = feed(106..=109, 2);
    k.discover(&c, &inv).unwrap();
    let before = k.stamp(&c).unwrap();
    let report = k
        .govern(&c, Limits::default(), || 100, &mut |b: &Brief| {
            Ok(Advice::Define {
                name: b.topic.field.clone(),
                reason: "字段名".into(),
                check: "核对名称".into(),
            })
        })
        .unwrap();
    assert_eq!(report.outcomes[0].result, "unknown");
    assert_eq!(k.stamp(&c).unwrap(), before);
    assert_eq!(k.decisions(&c, 1).unwrap()[0].subject, "cost");
    assert!(matches!(k.decisions(&guest, 1), Err(Fault::Denied)));
    assert!(matches!(k.latest_operations(&guest, 1), Err(Fault::Denied)));
}

#[test]
fn task_review_rechecks_one_key_at_a_time_and_keeps_the_rest() {
    let mut k = setup(":memory:");
    let c = context("multi");
    let mut inspected = Vec::new();
    for i in 0..30 {
        let object = Fact::object(
            100 + i,
            Class::Entity("replica".into()),
            format!("copy {i}"),
        );
        let relation = Fact::link(100 + i, 1, Kind::HasCopy, 100 + i);
        for fact in [object, relation] {
            inspected.push(fact.key());
            k.observe(
                &Observation {
                    record: Edit::Put(fact),
                    source: "registry".into(),
                    observed: 99,
                    until: 200,
                },
                100,
            )
            .unwrap();
        }
    }
    inspected.push(Key::Link(404));
    k.receipt(
        &c,
        Receipt {
            request: "multi".into(),
            initiator: 31,
            relay: None,
            executor: 21,
            observed: 98,
            inspected,
        },
    )
    .unwrap();
    let result = k.finish_task(&c).unwrap();
    assert_eq!(result.corrected.len(), 60);
    assert_eq!(result.review.findings.len(), 61);
    assert!(k.finish_task(&c).unwrap().corrected.is_empty());
    assert_eq!(k.latest_operations(&c, 3).unwrap().len(), 3);
}

#[test]
fn dependency_projection_keeps_branches_and_respects_authorized_pivots() {
    let mut k = setup(":memory:");
    let c = context("visual-projection");
    put(
        &mut k,
        &c,
        vec![
            from(40, "project"),
            from(41, "database"),
            from(42, "service"),
            Fact::link(21, 1, Kind::Requires, 41),
            Fact::link(22, 40, Kind::Requires, 41),
            Fact::link(23, 41, Kind::HostedOn, 32),
            Fact::link(24, 40, Kind::Requires, 42),
            Fact::link(25, 42, Kind::HostedOn, 30),
        ],
    )
    .unwrap();
    let at = k.stamp(&c).unwrap();
    let query = |at: Stamp, id, shared, output| Query::Dependencies {
        object: Reference { at, id },
        shared,
        budget: Budget { scans: 128, output },
    };
    let forward = k.query(&c, query(at.clone(), 1, false, 128)).unwrap();
    assert_eq!(forward.facts.len(), 6);
    assert_eq!(ids(&forward).iter().filter(|i| **i == 21).count(), 1);
    assert!(!ids(&forward).contains(&30));
    assert!(!ids(&forward).contains(&40));
    let consumers = k.query(&c, query(at.clone(), 41, true, 128)).unwrap();
    assert_eq!(ids(&consumers), [41, 1, 40]);
    let shared = k.query(&c, query(at.clone(), 1, true, 128)).unwrap();
    assert_eq!(shared.facts.len(), 7);
    assert!(ids(&shared).contains(&40));
    assert!(!ids(&shared).contains(&42));
    let limited = k.query(&c, query(at.clone(), 1, true, 6)).unwrap();
    assert!(limited.truncated);
    assert_eq!(limited.facts.len(), 6);
    assert_eq!(k.stamp(&c).unwrap(), at);
    let mut restricted = host("restricted");
    restricted.relations = Some([21, 23].into());
    restricted.evidence = false;
    k.install(&restricted).unwrap();
    let other = Context {
        subject: "restricted",
        ..c
    };
    let a = k
        .query(&other, query(k.stamp(&other).unwrap(), 1, true, 128))
        .unwrap();
    assert_eq!(ids(&a), [1, 41, 32]);
    assert!(a.facts.iter().all(|f| f.evidence.is_none()));
    assert!(matches!(
        k.query(&other, query(at, 1, false, 2)),
        Err(Fault::Stale)
    ));
}

#[test]
fn mapping_a_query_uses_its_own_scope_without_reading_the_full_catalog() {
    let mut k = setup(":memory:");
    let c = context("map");
    put(
        &mut k,
        &c,
        vec![
            Fact::Level {
                level: Level {
                    id: "projects".into(),
                    name: "private project layer".into(),
                    description: "internal".into(),
                    parents: vec![],
                    order: 0,
                },
            },
            Fact::Level {
                level: Level {
                    id: "unrelated".into(),
                    name: "not in view".into(),
                    description: String::new(),
                    parents: vec![],
                    order: 0,
                },
            },
        ],
    )
    .unwrap();
    let mut p = host("member");
    p.objects = Some([1, 2, 21].into());
    p.evidence = false;
    k.install(&p).unwrap();
    for subject in ["editor", "member"] {
        let ctx = Context { subject, ..c };
        let object = reference(&k, &ctx, 1);
        let query = Query::Dependencies {
            object: object.clone(),
            shared: false,
            budget: Budget {
                scans: 96,
                output: 32,
            },
        };
        let ordinary = k.query(&ctx, query.clone()).unwrap();
        let reply = k.dispatch(&ctx, Request::Map(query)).unwrap();
        let Reply::Mapped { view, levels } = reply else {
            panic!("expected mapped answer")
        };
        assert_eq!(json!(view), json!(ordinary));
        assert!(levels.iter().all(|l| l.level.id != "unrelated"));
        let project = &levels
            .iter()
            .find(|l| l.level.id == "projects")
            .unwrap()
            .level;
        if subject == "member" {
            assert!(matches!(k.levels(&ctx), Err(Fault::Denied)));
            assert_eq!(project.name, "projects");
            assert_eq!(ids(&view), [1, 2, 21]);
            assert!(view.facts.iter().all(|doc| doc.evidence.is_none()));
        } else {
            assert_eq!(project.name, "private project layer");
            assert!(ids(&view).contains(&3));
        }
        assert_eq!(k.stamp(&ctx).unwrap(), object.at);
    }
}

#[test]
fn atlas_preserves_isolates_scope_and_version_across_pages() {
    use std::collections::BTreeSet;
    let dir = tempfile::tempdir().unwrap();
    let mut k = setup(dir.path().join("atlas.sqlite"));
    let c = context("atlas");
    put(
        &mut k,
        &c,
        vec![
            level("devices", &[]),
            level("services", &["devices"]),
            level("projects", &["services"]),
        ],
    )
    .unwrap();
    let page = |at: Stamp, after, limit| AtlasRequest { at, after, limit };
    let at = k.stamp(&c).unwrap();
    let first = k.atlas(&c, &page(at.clone(), None, 3)).unwrap();
    assert_eq!(first.after, Some(3));
    assert_eq!(first.layers.len(), 1);
    assert_eq!(first.layers[0].depth, 2);
    assert_eq!(first.layers[0].objects, [1]);
    assert_eq!(first.arcs, [(1, 2, 1), (1, 3, 2)]);
    assert_eq!(first.boundary, BTreeSet::from([1, 2, 3]));
    let second = k.atlas(&c, &page(at.clone(), first.after, 4096)).unwrap();
    assert_eq!(second.after, None);
    assert!(second.nodes.iter().any(|n| n.id == 31));
    assert!(second.boundary.contains(&21));
    assert_eq!(second.layers.len(), 2);
    assert!(second.layers.iter().all(|l| l.objects == [21]));
    assert_eq!(k.stamp(&c).unwrap(), at);
    assert!(matches!(
        k.atlas(&c, &page(at.clone(), None, 4097)),
        Err(Fault::Invalid(_))
    ));
    let mut policy = Policy::reader("limited", 1, 1, 170, [1, 2, 3, 31]);
    policy.relations = Some([1, 3].into_iter().collect());
    k.install(&policy).unwrap();
    let limited = Context {
        subject: "limited",
        ..c
    };
    let read = page(k.stamp(&limited).unwrap(), None, 10);
    let narrow = k.atlas(&limited, &read).unwrap();
    assert_eq!(narrow.nodes.len(), 4);
    assert!(narrow.layers.is_empty());
    assert_eq!(narrow.arcs, [(1, 2, 1)]);
    assert!(narrow.boundary.is_empty());
    assert_eq!(narrow.until, 170);
    let text = serde_json::to_string(&narrow).unwrap();
    assert!(!text.contains("device-21") && !text.contains("evidence"));
    assert!(matches!(
        k.atlas(&limited, &page(read.at.clone(), Some(20), 2)),
        Err(Fault::Denied)
    ));
    let mut link = Fact::link(101, 31, Kind::Requires, 20);
    if let Fact::Link { until, .. } = &mut link {
        *until = Some(120)
    }
    put(&mut k, &c, vec![link]).unwrap();
    assert!(matches!(
        k.atlas(&c, &page(at, Some(3), 60)),
        Err(Fault::Stale)
    ));
    let q = page(k.stamp(&c).unwrap(), None, 50);
    let now = k.atlas(&c, &q).unwrap();
    assert_eq!(now.until, 120);
    assert!(now.arcs.contains(&(31, 20, 101)));
    let later = k.atlas(&Context { now: 120, ..c }, &q).unwrap();
    assert!(!later.arcs.contains(&(31, 20, 101)));
    assert_eq!(later.until, 1000);
}

#[path = "dependency_pages.rs"]
mod dependency_pages;
#[path = "pattern_scenarios.rs"]
mod pattern_scenarios;

#[path = "current_tests.rs"]
mod current_tests;
