use super::*;

fn dataset() -> Kernel {
    dataset_at(":memory:")
}

fn dataset_at(path: impl AsRef<std::path::Path>) -> Kernel {
    let mut k = Kernel::open(path).unwrap();
    k.install(&host("editor")).unwrap();
    put(
        &mut k,
        &context("pattern"),
        vec![
            from(1, "project"),
            from(2, "project"),
            from(3, "project"),
            from(4, "project"),
            from(5, "database"),
            from(6, "database"),
            from(7, "project"),
            Fact::link(11, 1, Kind::Requires, 5),
            Fact::link(12, 2, Kind::Requires, 5),
            Fact::link(13, 3, Kind::Requires, 6),
            Fact::Link {
                id: 14,
                source: 4,
                kind: Kind::Requires,
                target: 6,
                until: Some(110),
            },
        ],
    )
    .unwrap();
    k
}

fn request(k: &Kernel, c: &Context<'_>) -> PatternRequest {
    PatternRequest {
        at: k.stamp(c).unwrap(),
        centers: vec![6, 5, 6],
        budget: Budget {
            scans: 200,
            output: 64,
        },
    }
}

#[test]
fn repeated_patterns_need_distinct_centers_and_participants() {
    let mut k = dataset();
    let c = context("pattern");
    let mut q = request(&k, &c);
    let initial = k.patterns(&c, &q).unwrap();
    assert_eq!(initial.centers, 2);
    assert_eq!(
        (initial.patterns[0].count, initial.output, initial.until),
        (2, 4, 110)
    );
    q.centers = vec![5, 5, 5];
    assert!(k.patterns(&c, &q).unwrap().patterns.is_empty());
    q.centers = vec![5, 6];
    assert_eq!(k.patterns(&c, &q).unwrap().patterns, initial.patterns);
    q.at = put(
        &mut k,
        &c,
        vec![
            Fact::link(15, 2, Kind::Requires, 5),
            Fact::link(16, 5, Kind::Requires, 5),
        ],
    )
    .unwrap();
    assert_eq!(k.patterns(&c, &q).unwrap().patterns, initial.patterns);
    q.at = put(
        &mut k,
        &c,
        (1..=6)
            .map(|id| {
                Fact::object(
                    id,
                    Class::Entity(if id < 5 { "project" } else { "database" }.into()),
                    "同名",
                )
            })
            .collect(),
    )
    .unwrap();
    let renamed = k.patterns(&c, &q).unwrap();
    assert_eq!(renamed.refreshed, 0);
    assert_eq!(initial.patterns[0].shape, renamed.patterns[0].shape);
    assert!(
        renamed.patterns[0]
            .examples
            .iter()
            .all(|e| e.center.name == "同名" && e.neighbors.iter().all(|p| p.node.name == "同名"))
    );
    q.at = put(&mut k, &c, vec![Fact::link(17, 7, Kind::Requires, 5)]).unwrap();
    let extra = k.patterns(&c, &q).unwrap();
    assert_eq!(extra.patterns.len(), 1);
    assert_eq!(extra.patterns[0].count, 2);
    assert_eq!(extra.patterns[0].examples[0].participants, 3);
    assert_eq!((extra.refreshed, extra.output), (1, 5));
}

#[test]
fn pattern_scope_expiry_and_truncation_are_enforced_even_after_a_cache_hit() {
    let mut k = dataset();
    let c = context("pattern");
    let q = request(&k, &c);
    let initial = k.patterns(&c, &q).unwrap();
    assert_eq!(k.patterns(&c, &q).unwrap().scanned, 0);
    let mut limited = request(&k, &c);
    limited.budget.scans = 3;
    let report = k.patterns(&c, &limited).unwrap();
    assert_eq!(report.incomplete, [6]);
    assert_eq!(report.scanned + report.reused_scans, 3);
    assert!(report.patterns.is_empty());
    limited.budget = Budget {
        output: 3,
        scans: 4,
    };
    let report = k.patterns(&c, &limited).unwrap();
    assert!(report.sampled && report.patterns.is_empty() && report.incomplete.is_empty());
    assert_eq!(k.patterns(&c, &q).unwrap().patterns, initial.patterns);
    let late = Context {
        now: 110,
        ..c.clone()
    };
    let expired = k.patterns(&late, &q).unwrap();
    assert!(expired.patterns.is_empty());
    assert_eq!(expired.refreshed, 1);
    assert_eq!(k.patterns(&c, &q).unwrap().patterns, initial.patterns);
    let mut p = Policy::reader("editor", 2, 1, 900, [1, 2, 3, 5, 6]);
    p.relations = None;
    k.install(&p).unwrap();
    assert!(matches!(k.patterns(&c, &q), Err(Fault::Stale)));
    let mut restricted = request(&k, &c);
    let hidden = k.patterns(&c, &restricted).unwrap();
    assert!(hidden.patterns.is_empty());
    assert_eq!(
        (hidden.scanned, hidden.until, hidden.reused_scans),
        (3, 900, 0)
    );
    restricted.centers.push(4);
    assert!(matches!(k.patterns(&c, &restricted), Err(Fault::Denied)));
    p.version = 3;
    p.objects = None;
    p.relations = Some([11, 12, 13].into());
    k.install(&p).unwrap();
    let hidden = k.patterns(&c, &request(&k, &c)).unwrap();
    assert!(hidden.patterns.is_empty());
    assert_eq!(hidden.scanned, 3);
    p.version = 4;
    p.relations = None;
    k.install(&p).unwrap();
    let body = json!({"patterns":request(&k,&c)});
    let reply = k.exchange(&c, body.to_string().as_bytes());
    assert_eq!(reply["patterns"]["patterns"].as_array().unwrap().len(), 1);
    assert!(!reply.to_string().contains("evidence"));
    assert!(!reply.to_string().contains("wiki"));
}

#[test]
fn related_labels_directions_and_concept_bridges_do_not_mix() {
    let mut k = dataset();
    let c = context("pattern");
    let mut q = request(&k, &c);
    q.at = put(
        &mut k,
        &c,
        vec![
            Fact::object(8, Class::Concept, "abstract"),
            Fact::object(9, Class::Concept, "schema"),
            Fact::link(21, 5, Kind::Related("takes".into()), 1),
            Fact::link(22, 5, Kind::Related("takes".into()), 2),
            Fact::link(23, 6, Kind::Related("takes".into()), 3),
            Fact::link(24, 6, Kind::Related("sends".into()), 4),
            Fact::link(25, 4, Kind::Related("takes".into()), 6),
            Fact::link(26, 5, Kind::ConceptOf, 8),
            Fact::link(27, 6, Kind::ConceptOf, 8),
            Fact::link(28, 5, Kind::ConceptOf, 9),
            Fact::link(29, 6, Kind::ConceptOf, 9),
        ],
    )
    .unwrap();
    q.centers.extend([8, 9]);
    assert_eq!(k.patterns(&c, &q).unwrap().patterns.len(), 1);
    q.at = put(
        &mut k,
        &c,
        vec![Fact::link(30, 6, Kind::Related("takes".into()), 4)],
    )
    .unwrap();
    let report = k.patterns(&c, &q).unwrap();
    assert_eq!(report.patterns.len(), 2);
    assert_eq!(report.patterns[0].shape.direction, Direction::Outgoing);
    assert_eq!(report.patterns[0].shape.kind, Kind::Related("takes".into()));
}

#[test]
fn large_rows_stop_locally_and_do_not_starve_other_centers() {
    let mut k = dataset();
    let c = context("wide");
    let mut q = request(&k, &c);
    q.at = put(
        &mut k,
        &c,
        (100..4200)
            .map(|id| Fact::link(id, 2, Kind::Requires, 5))
            .collect(),
    )
    .unwrap();
    q.budget.scans = 5000;
    let report = k.patterns(&c, &q).unwrap();
    assert_eq!(report.incomplete, [5]);
    assert_eq!(report.scanned, 4098);
    assert_eq!(report.patterns[0].examples[0].participants, 2);
    assert_eq!(report.output, 4);
    let repeat = k.patterns(&c, &q).unwrap();
    assert_eq!(repeat.scanned, 4096);
    assert_eq!(repeat.reused_scans, 2);
    assert_eq!(repeat.incomplete, [5]);
}

struct Explain(PatternAdvice);
impl Curator for Explain {
    fn consider(&mut self, _: &Brief) -> Outcome<Advice> {
        panic!("no field prompt")
    }
    fn interpret(&mut self, b: &PatternBrief) -> Outcome<PatternAdvice> {
        assert!(b.pattern.examples.len() <= 5);
        assert!(b.pattern.examples.iter().all(|e| e.neighbors.len() == 2));
        let brief = serde_json::to_string(b).unwrap();
        assert!(!brief.contains("project-1"));
        assert!(!brief.contains("database-5"));
        Ok(self.0.clone())
    }
}

#[test]
fn reviews_are_bounded_rechecked_and_never_change_the_graph() {
    let mut k = dataset();
    let c = context("explain");
    let mut q = request(&k, &c);
    let mut pi = Explain(PatternAdvice::Wiki {
        object: 5,
        text: "变更前核对项目".into(),
        reason: "多个项目共用".into(),
    });
    let mut invalid = Explain(PatternAdvice::Check {
        object: 1,
        question: "participant, not center".into(),
    });
    assert!(
        k.interpret_patterns(&c, &q, 2, || 100, &mut invalid)
            .is_err()
    );
    let mut ticks = [100, 100, 110].into_iter();
    assert!(matches!(
        k.interpret_patterns(&c, &q, 2, || ticks.next().unwrap(), &mut pi),
        Err(Fault::Stale)
    ));
    assert!(k.decisions(&c, 5).unwrap().is_empty());
    q.budget.scans = 2;
    let short = k.interpret_patterns(&c, &q, 1, || 100, &mut pi).unwrap();
    assert!(short.incomplete && short.calls == 0);
    q.budget.scans = 50;
    assert_eq!(
        k.interpret_patterns(&c, &q, 0, || 100, &mut pi)
            .unwrap()
            .pending,
        1
    );
    let result = k.interpret_patterns(&c, &q, 1, || 100, &mut pi).unwrap();
    assert_eq!(result.calls, 1);
    assert_eq!(result.decisions[0].links, [11, 12, 13, 14]);
    let replay = k.interpret_patterns(&c, &q, 1, || 100, &mut pi).unwrap();
    assert_eq!((replay.calls, replay.reused), (0, 1));
    let history = k.decisions(&c, 1).unwrap();
    assert!(history[0].subject.contains("#11"));
    assert_eq!(history[0].result, "wiki");
    assert_eq!(q.at, k.stamp(&c).unwrap());
    assert!(k.journal(&c).unwrap().operations.is_empty());
    q.at = put(
        &mut k,
        &c,
        vec![Fact::Wiki {
            object: 5,
            text: "只核对当前项目".into(),
        }],
    )
    .unwrap();
    assert_eq!(
        k.interpret_patterns(&c, &q, 1, || 100, &mut pi)
            .unwrap()
            .calls,
        1
    );
    let mut p = host("editor");
    p.version += 1;
    p.audit = false;
    k.install(&p).unwrap();
    assert!(matches!(
        k.interpret_patterns(&c, &request(&k, &c), 1, || 100, &mut pi),
        Err(Fault::Denied)
    ));
    assert!(
        k.exchange(&c, br#"{"interpret":{}}"#)
            .get("error")
            .is_some()
    );
}

#[test]
fn interpretation_never_records_a_reply_after_a_concurrent_change_or_revocation() {
    struct Concurrent(Kernel, bool);
    impl Curator for Concurrent {
        fn consider(&mut self, _: &Brief) -> Outcome<Advice> {
            panic!("unexpected field prompt")
        }
        fn interpret(&mut self, _: &PatternBrief) -> Outcome<PatternAdvice> {
            if self.1 {
                self.0.install(&Policy::reader("editor", 2, 1, 200, [5]))?;
            } else {
                put(
                    &mut self.0,
                    &context("concurrent"),
                    vec![Fact::link(15, 7, Kind::Requires, 5)],
                )?;
            }
            Ok(PatternAdvice::Keep {
                reason: "原有说明已经足够".into(),
            })
        }
    }
    for revoke in [false, true] {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("concurrent.sqlite");
        let mut k = dataset_at(&path);
        let mut other = Concurrent(Kernel::open(&path).unwrap(), revoke);
        let c = context("review");
        let q = request(&k, &c);
        let result = k.interpret_patterns(&c, &q, 1, || 100, &mut other);
        if revoke {
            assert!(matches!(result, Err(Fault::Denied)));
        } else {
            assert!(matches!(result, Err(Fault::Stale)));
        }
        other.0.install(&host("auditor")).unwrap();
        let auditor = Context {
            subject: "auditor",
            ..c
        };
        assert!(other.0.decisions(&auditor, 1).unwrap().is_empty());
    }
}

#[test]
fn pattern_proposal_requires_five_centers_and_is_not_membership() {
    let mut k = dataset();
    let c = context("proposal");
    let mut q = request(&k, &c);
    let mut pi = Explain(PatternAdvice::Propose {
        name: "共享数据库".into(),
        meaning: "两个项目直接依赖同一库".into(),
        check: "副本不能代替项目".into(),
    });
    assert!(k.interpret_patterns(&c, &q, 1, || 100, &mut pi).is_err());
    assert!(k.decisions(&c, 1).unwrap().is_empty());
    let mut facts = vec![];
    for id in 20..=22 {
        q.centers.push(id);
        facts.extend([
            from(id, "database"),
            Fact::link(id * 2, 1, Kind::Requires, id),
            Fact::link(id * 2 + 1, 2, Kind::Requires, id),
        ]);
    }
    q.at = put(&mut k, &c, facts).unwrap();
    let result = k.interpret_patterns(&c, &q, 1, || 100, &mut pi).unwrap();
    assert_eq!(result.decisions[0].links.len(), 10);
    assert_eq!(k.decisions(&c, 1).unwrap()[0].result, "proposed");
    assert_eq!(q.at, k.stamp(&c).unwrap());
    assert_eq!(details(&mut k, &c, 20).nodes.len(), 1);
}

#[test]
fn sharing_a_field_does_not_define_membership_or_override_an_exception() {
    let mut k = setup(":memory:");
    let c = context("category");
    let mut inv = feed(100..=105, 1);
    for asset in &mut inv.assets {
        asset.categories = None;
    }
    k.discover(&c, &inv).unwrap();
    let before = k.stamp(&c).unwrap();
    let result = k
        .govern(&c, Limits::default(), || 100, &mut define_cost)
        .unwrap();
    assert_eq!(result.outcomes[0].result, "proposed");
    assert_eq!(result.outcomes[0].concept, None);
    assert_eq!(before, k.stamp(&c).unwrap());
    k.discover(&c, &feed(100..=104, 2)).unwrap();
    let report = k
        .govern(&c, Limits::default(), || 100, &mut define_cost)
        .unwrap();
    let concept = report.outcomes[0].concept.unwrap();
    assert_eq!(ids(&details(&mut k, &c, 100)), [100, concept]);
    assert_eq!(ids(&details(&mut k, &c, 105)), [105]);
    let mut phone = feed(106..=106, 3);
    phone.assets[0].name = "自购手机".into();
    phone.assets[0].categories = Some(vec!["个人设备".into()]);
    k.discover(&c, &phone).unwrap();
    let report = k
        .govern(&c, Limits::default(), || 100, &mut define_cost)
        .unwrap();
    assert_eq!(report.calls, 0);
    assert_eq!(ids(&details(&mut k, &c, 106)), [106]);
    assert!(
        details(&mut k, &c, 106).fields["cost"]
            .definitions
            .is_empty()
    );
}

#[test]
fn explicit_category_withdrawal_only_retires_generated_links() {
    let mut k = setup(":memory:");
    let c = context("reclassified");
    k.discover(&c, &feed(100..=104, 1)).unwrap();
    let r = k
        .govern(&c, Limits::default(), || 100, &mut define_cost)
        .unwrap();
    let concept = r.outcomes[0].concept.unwrap();
    let mut update = feed(100..=101, 2);
    for a in &mut update.assets {
        a.categories = None;
    }
    assert_eq!(k.discover(&c, &update).unwrap().applied, 0);
    let membership = details(&mut k, &c, 100)
        .facts
        .into_iter()
        .find_map(|d| match d.fact {
            Fact::Link {
                id,
                kind: Kind::ConceptOf,
                ..
            } => Some(id),
            _ => None,
        })
        .unwrap();
    put(
        &mut k,
        &c,
        vec![Fact::Link {
            id: membership,
            source: 100,
            kind: Kind::ConceptOf,
            target: concept,
            until: Some(140),
        }],
    )
    .unwrap();
    update = feed(100..=102, 3);
    update.assets[0].categories = Some(vec![]);
    update.assets[1].categories = Some(vec!["owned".into()]);
    update.assets[2].categories = Some(vec![]);
    let withdrawn = k.discover(&c, &update).unwrap();
    assert_eq!(withdrawn.applied, 2);
    assert_eq!(withdrawn.retained, [Key::Link(membership)]);
    k.govern(&c, Limits::default(), || 100, &mut define_cost)
        .unwrap();
    assert_eq!(ids(&details(&mut k, &c, 100)), [100, concept]);
    for id in [101, 102] {
        let resource = details(&mut k, &c, id);
        assert_eq!(ids(&resource), [id]);
        assert!(resource.fields["cost"].value.is_some());
    }
    assert_eq!(ids(&details(&mut k, &c, 103)), [103, concept]);
    k.discover(&c, &feed(101..=101, 4)).unwrap();
    let restored = k
        .govern(&c, Limits::default(), || 100, &mut define_cost)
        .unwrap();
    assert_eq!(restored.calls, 0);
    assert_eq!(ids(&details(&mut k, &c, 101)), [101, concept]);
}

#[test]
fn only_decision_evidence_counts_even_when_the_result_is_empty() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("usage.sqlite");
    let mut k = setup(&path);
    let c = context("review");
    let at = put(
        &mut k,
        &c,
        vec![
            Fact::Define {
                object: 7,
                field: "cost".into(),
                definition: Definition {
                    format: DataType::Number,
                    unit: Some("JPY".into()),
                    meaning: "rental cost".into(),
                    required: true,
                },
            },
            Fact::Attribute {
                object: 21,
                field: "cost".into(),
                unit: Some("JPY".into()),
                value: json!(3000),
            },
            Fact::link(37, 20, Kind::ConceptOf, 7),
        ],
    )
    .unwrap();
    k.atlas(
        &context("atlas"),
        &AtlasRequest {
            at: at.clone(),
            after: None,
            limit: 100,
        },
    )
    .unwrap();
    details(&mut k, &context("browse"), 21);
    for _ in 0..2 {
        k.query(
            &context("search"),
            Query::Search {
                term: "rental".into(),
                after: None,
                limit: 10,
            },
        )
        .unwrap();
    }
    let filter = Query::Filter {
        at: at.clone(),
        candidates: vec![21, 21],
        conditions: vec![Condition {
            field: "cost".into(),
            unit: Some("JPY".into()),
            test: Test::AtMost(10),
        }],
    };
    for _ in 0..2 {
        let result = k.query(&context("price"), filter.clone()).unwrap();
        assert!(result.nodes.is_empty() && result.unknown.is_empty());
    }
    let log = k.journal(&context("price")).unwrap();
    assert!(log.operations.is_empty());
    assert!(
        matches!(&log.actions[0].event, Event::Lookup{objects,purpose:Some(LookupPurpose::Question{uses,..})}
        if objects.is_empty() && matches!(uses.as_slice(),[ConceptUse::Filter{concept:7,member:21,relation:10,..}]))
    );
    let first = k
        .query(
            &context("members"),
            Query::Explore {
                walk: Walk {
                    root: Reference {
                        at: at.clone(),
                        id: 7,
                    },
                    steps: vec![Hop {
                        direction: Direction::Incoming,
                        kind: Some(Kind::ConceptOf),
                    }],
                    repeat: false,
                },
                budget: Budget {
                    scans: 1,
                    output: 1,
                },
            },
        )
        .unwrap();
    k.query(
        &context("members"),
        Query::Resume {
            cursor: first.cursor.unwrap(),
            budget: Budget {
                scans: 8,
                output: 8,
            },
        },
    )
    .unwrap();
    let legacy: Event = serde_json::from_str(r#"{"lookup":{"objects":[7]}}"#).unwrap();
    super::super::journal::record(&k.store.db, &context("old"), at.revision, &legacy).unwrap();
    k.checkpoint().unwrap();
    drop(k);
    let mut k = Kernel::open(&path).unwrap();
    let tasks = [
        "price", "atlas", "price", "search", "members", "browse", "missing", "old",
    ]
    .map(String::from);
    let report = k.concept_usage(&c, "editor", &tasks).unwrap();
    assert_eq!(report.questions, 3);
    assert_eq!(report.used, [(7, 2)].into());
    assert_eq!(report.unknown, ["missing", "old"]);
    assert_eq!(report.at, at);
    let mut reader = Policy::reader("guest", 1, 1, 999, [21]);
    reader.fields = None;
    k.install(&reader).unwrap();
    let guest = Context {
        subject: "guest",
        task: "price",
        now: 101,
    };
    assert!(matches!(
        k.concept_usage(&guest, "editor", &tasks),
        Err(Fault::Denied)
    ));
    let Query::Filter {
        conditions,
        candidates,
        ..
    } = filter
    else {
        unreachable!()
    };
    k.query(
        &guest,
        Query::Filter {
            at: k.stamp(&guest).unwrap(),
            conditions,
            candidates,
        },
    )
    .unwrap();
    let restricted = k.concept_usage(&c, "guest", &["price".into()]).unwrap();
    assert_eq!(restricted.questions, 1);
    assert!(restricted.used.is_empty());
}

#[test]
fn comparing_one_relation_does_not_poison_real_queries_or_reveal_private_evidence() {
    let mut k = dataset();
    let c = context("contrast");
    let q = request(&k, &c);
    let baseline = k.patterns(&c, &q).unwrap();
    let after = k.patterns_without(&c, &q, 14).unwrap();
    assert_eq!(after.omitted, Some(14));
    assert_eq!((after.refreshed, after.reused_scans), (1, 2));
    assert!(after.patterns.is_empty());
    assert_eq!(k.patterns(&c, &q).unwrap().patterns, baseline.patterns);
    assert_eq!(k.stamp(&c).unwrap(), q.at);
    assert!(matches!(
        k.patterns_without(
            &Context {
                now: 110,
                ..c.clone()
            },
            &q,
            14
        ),
        Err(Fault::Denied)
    ));
    let mut scoped = Policy::reader("scoped", 1, 1, 500, [1, 2, 3, 5, 6]);
    scoped.relations = None;
    k.install(&scoped).unwrap();
    let limited = Context {
        subject: "scoped",
        ..c
    };
    let q = request(&k, &limited);
    let at = q.at.clone();
    assert!(matches!(
        k.patterns_without(&limited, &q, 14),
        Err(Fault::Denied)
    ));
    assert!(matches!(
        k.query(
            &limited,
            Query::Relation {
                at: at.clone(),
                id: 14
            }
        ),
        Err(Fault::Denied)
    ));
    let source = k
        .query(
            &limited,
            Query::Relation {
                at: at.clone(),
                id: 11,
            },
        )
        .unwrap();
    assert_eq!(ids(&source), [1, 5]);
    assert_eq!(source.facts[0].evidence, None);
    let available = k
        .query(
            &limited,
            Query::Centers {
                at: at.clone(),
                after: None,
                limit: 4,
            },
        )
        .unwrap();
    assert_eq!(ids(&available), [1, 2, 3, 5]);
    assert!(available.truncated);
    assert!(available.facts.is_empty());
    let last = k
        .query(
            &limited,
            Query::Centers {
                at: at.clone(),
                after: available.after,
                limit: 4,
            },
        )
        .unwrap();
    assert_eq!(ids(&last), [6]);
    assert!(!last.truncated && last.after.is_none());
    assert!(matches!(
        k.query(
            &limited,
            Query::Centers {
                at: at.clone(),
                after: Some(Reference { at, id: 4 }),
                limit: 4
            }
        ),
        Err(Fault::Denied)
    ));
}

#[test]
fn reviewer_starts_from_recent_changes_including_previous_endpoints() {
    let mut k = dataset();
    let c = context("changes");
    let scope = k.recent_centers(&c, 128).unwrap();
    assert!(!scope.truncated);
    assert_eq!(
        scope
            .centers
            .iter()
            .copied()
            .collect::<std::collections::BTreeSet<_>>(),
        [1, 2, 3, 4, 5, 6].into()
    );
    let mut q = request(&k, &c);
    q.centers = scope.centers;
    assert_eq!(k.patterns(&c, &q).unwrap().patterns.len(), 1);
    let mutation = Batch {
        at: q.at.clone(),
        evidence: "move".into(),
        changes: vec![Edit::Put(Fact::link(14, 7, Kind::Requires, 5))],
    };
    k.confirm(&c, &mutation).unwrap();
    let narrow = k.recent_centers(&c, 4).unwrap();
    assert!(narrow.truncated);
    assert_eq!(narrow.centers, [7, 5, 4, 6]);
    let scope = k.recent_centers(&c, 128).unwrap();
    q.centers = scope.centers;
    q.at = scope.at;
    let changed = k.patterns(&c, &q).unwrap();
    assert!(changed.patterns.is_empty());
    assert_eq!(changed.refreshed, 4);
    let removal = Batch {
        at: q.at.clone(),
        evidence: "withdraw".into(),
        changes: vec![Edit::Remove(Key::Link(14))],
    };
    k.confirm(&c, &removal).unwrap();
    assert_eq!(k.recent_centers(&c, 2).unwrap().centers, [7, 5]);
    k.install(&Policy::reader("viewer", 1, 1, 900, [7, 5]))
        .unwrap();
    let guest = Context {
        subject: "viewer",
        ..c
    };
    assert!(matches!(k.recent_centers(&guest, 128), Err(Fault::Denied)));
}

#[test]
fn a_learned_direction_can_be_tried_on_a_new_project_without_copying_members() {
    let mut k = dataset();
    let c = context("new-question");
    let found = k.patterns(&c, &request(&k, &c)).unwrap();
    let p = &found.patterns[0];
    assert_eq!(p.shape.neighbor, "project");
    // An unseen bank of resources. One more project reaches the database
    // through a copy. Another project uses an unrelated database.
    put(
        &mut k,
        &c,
        vec![
            from(21, "project"),
            from(22, "project"),
            from(23, "database"),
            from(24, "replica"),
            from(25, "project"),
            from(26, "project"),
            from(27, "database"),
            from(28, "service"),
            Fact::link(31, 21, Kind::Requires, 23),
            Fact::link(32, 22, Kind::Requires, 23),
            Fact::link(33, 25, Kind::HasCopy, 24),
            Fact::link(34, 24, Kind::Requires, 23),
            Fact::link(35, 26, Kind::Requires, 27),
            Fact::link(36, 28, Kind::Requires, 23),
        ],
    )
    .unwrap();
    let budget = Budget {
        scans: 32,
        output: 32,
    };
    let target = reference(&k, &c, 23);
    let first = k
        .query(
            &c,
            Query::Explore {
                walk: Walk {
                    root: target.clone(),
                    steps: vec![Hop {
                        direction: p.shape.direction,
                        kind: Some(p.shape.kind.clone()),
                    }],
                    repeat: false,
                },
                budget,
            },
        )
        .unwrap();
    let projects = first
        .nodes
        .iter()
        .filter(|n| n.class == Class::Entity(p.shape.neighbor.clone()))
        .map(|n| n.id)
        .collect::<Vec<_>>();
    assert_eq!(projects, [21, 22]);
    assert_eq!(first.scanned, 4);
    assert!(!first.truncated && first.decision.is_none());
    let broader = k
        .query(
            &c,
            Query::Dependencies {
                object: target.clone(),
                shared: true,
                budget,
            },
        )
        .unwrap();
    assert_eq!(ids(&broader), [23, 21, 22, 24, 28, 25]);
    assert_eq!(broader.scanned, 5);
    assert_eq!(k.stamp(&c).unwrap(), target.at);
    let mut limited = Policy::reader("limited", 1, 1, 900, [23, 21, 24, 28, 25]);
    limited.relations = None;
    k.install(&limited).unwrap();
    let guest = Context {
        subject: "limited",
        ..c
    };
    let current = k
        .query(
            &guest,
            Query::Dependencies {
                object: reference(&k, &guest, 23),
                shared: true,
                budget,
            },
        )
        .unwrap();
    assert!(!ids(&current).contains(&22));
    assert_eq!(current.decision, None);
}
