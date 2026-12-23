use super::*;
use serde_json::Value;

fn learner(task: &str) -> Context<'_> {
    Context {
        subject: "learner",
        task,
        now: 100,
    }
}

fn policy() -> Policy {
    Policy {
        write: false,
        audit: false,
        confirm: false,
        evidence: false,
        editable: Some(Default::default()),
        ..host("learner")
    }
}

fn write(k: &mut Kernel, c: &Context<'_>, changes: Value) -> Outcome<KnowledgeResult> {
    let id = |s: &str| s.parse().map_err(|_| Fault::Denied);
    k.write_knowledge(
        c,
        &k.stamp(c)?,
        "local handoff".into(),
        serde_json::from_value(changes)?,
        id,
        id,
    )
}

#[test]
fn learning_needs_an_explicit_versioned_grant_and_an_active_task() {
    let mut k = setup(":memory:");
    let c = learner("teach");
    let note = json!([{"op":"note","object":"21","text":"unknown"}]);
    k.install(&policy()).unwrap();
    k.begin_task(&c).unwrap();
    assert!(matches!(
        write(&mut k, &c, note.clone()),
        Err(Fault::Denied)
    ));
    assert!(matches!(
        k.install_learner(&host("root")),
        Err(Fault::Denied)
    ));
    k.install_learner(&Policy {
        version: 2,
        ..policy()
    })
    .unwrap();
    assert!(matches!(
        write(&mut k, &c, note.clone()),
        Err(Fault::Denied)
    ));
    let c = learner("teach-again");
    assert!(matches!(
        write(&mut k, &c, note.clone()),
        Err(Fault::Denied)
    ));
    k.begin_task(&c).unwrap();
    assert!(matches!(
        put(&mut k, &c, vec![Fact::link(55, 5, Kind::Owner, 21)]),
        Err(Fault::Denied)
    ));
    assert!(matches!(k.journal(&c), Err(Fault::Denied)));
    write(&mut k, &c, note.clone()).unwrap();
    k.end_task(&context(c.task), TaskState::Completed).unwrap();
    assert!(matches!(
        write(&mut k, &c, note.clone()),
        Err(Fault::Denied)
    ));
    k.install(&Policy {
        version: 3,
        ..policy()
    })
    .unwrap();
    let c = learner("revoked");
    k.begin_task(&c).unwrap();
    assert!(matches!(write(&mut k, &c, note), Err(Fault::Denied)));
}

#[test]
fn correcting_a_generated_name_keeps_the_identity_class_and_explicit_aliases() {
    let mut k = setup(":memory:");
    let c = learner("rename");
    k.install_learner(&policy()).unwrap();
    k.begin_task(&c).unwrap();
    let id = write(
        &mut k,
        &c,
        json!([
            {"op":"entity","id":"$e","name":"交接资料","entity":"打样设备","aliases":["Q7-Z9"]},
            {"op":"note","object":"$e","text":"外借未知"}
        ]),
    )
    .unwrap()
    .touched["$e"];
    assert!(matches!(
        write(
            &mut k,
            &c,
            json!([{"op":"rename","object":"21","name":"other"}])
        ),
        Err(Fault::Denied)
    ));
    assert!(matches!(
        write(
            &mut k,
            &c,
            json!([{"op":"note","object":"$e","text":"old"}])
        ),
        Err(Fault::Invalid("unknown_local_name"))
    ));
    write(
        &mut k,
        &c,
        json!([{"op":"rename","object":id.to_string(),"name":"青岚打样机"}]),
    )
    .unwrap();
    let find = |k: &mut Kernel, label: &str| {
        k.query(
            &c,
            Query::ResolveName {
                term: label.into(),
                class: Class::Entity("打样设备".into()),
                after: None,
                limit: 10,
            },
        )
        .unwrap()
        .nodes
    };
    assert!(find(&mut k, "交接资料").is_empty());
    assert_eq!(find(&mut k, "Q7-Z9")[0].id, id);
    assert_eq!(find(&mut k, "青岚打样机")[0].id, id);
    write(
        &mut k,
        &c,
        json!([{"op":"rename","object":id.to_string(),"name":"青岚打样机","aliases":[]}]),
    )
    .unwrap();
    assert!(find(&mut k, "Q7-Z9").is_empty());
    assert!(
        k.query(
            &c,
            Query::Details {
                object: reference(&k, &c, id),
                wiki: true
            }
        )
        .unwrap()
        .facts
        .iter()
        .any(|doc| matches!(&doc.fact,Fact::Wiki{text,..} if text=="外借未知"))
    );
}

#[test]
fn knowledge_origin_follows_the_exact_revision_and_respects_manual_removal() {
    let mut k = setup(":memory:");
    let c = learner("learn");
    k.install_learner(&policy()).unwrap();
    k.begin_task(&c).unwrap();
    let note = json!([{"op":"note","object":"21","text":"same"}]);
    write(&mut k, &c, note.clone()).unwrap();
    let question = |k: &Kernel| Query::Details {
        object: reference(k, &c, 21),
        wiki: true,
    };
    assert!(
        k.query_with_origins(&c, question(&k))
            .unwrap()
            .1
            .contains(&Key::Wiki(21))
    );
    let admin = context("manual");
    put(
        &mut k,
        &admin,
        vec![Fact::Wiki {
            object: 21,
            text: "same".into(),
        }],
    )
    .unwrap();
    assert!(k.query_with_origins(&c, question(&k)).unwrap().1.is_empty());
    assert!(matches!(
        write(&mut k, &c, note.clone()),
        Err(Fault::Denied)
    ));
    k.apply(
        &admin,
        &Batch {
            at: k.stamp(&admin).unwrap(),
            evidence: "manual removal".into(),
            changes: vec![Edit::Remove(Key::Wiki(21))],
        },
    )
    .unwrap();
    assert!(matches!(write(&mut k, &c, note), Err(Fault::Denied)));
    k.end_task(&context(c.task), TaskState::Completed).unwrap();
    let checked = k.review_task(&context(c.task)).unwrap();
    assert!(
        checked
            .knowledge
            .unwrap()
            .superseded
            .contains(&Key::Wiki(21))
    );
    assert!(matches!(
        checked.review.findings[0].verdict,
        Verdict::Superseded
    ));
}

#[test]
fn organization_cannot_indirectly_change_existing_responsibilities() {
    let mut k = setup(":memory:");
    let c = learner("group");
    k.install_learner(&policy()).unwrap();
    k.begin_task(&c).unwrap();
    assert!(matches!(
        write(
            &mut k,
            &c,
            json!([{"op":"member","group":"4","object":"30"}])
        ),
        Err(Fault::Denied)
    ));
    let g = write(
        &mut k,
        &c,
        json!([
            {"op":"group","id":"$g","name":"independent"},
            {"op":"member","group":"$g","object":"32"}
        ]),
    )
    .unwrap()
    .touched["$g"];
    let admin = context("owner");
    put(&mut k, &admin, vec![Fact::link(170, 4, Kind::Member, g)]).unwrap();
    assert!(matches!(
        write(
            &mut k,
            &c,
            json!([{"op":"member","group":g.to_string(),"object":"30"}])
        ),
        Err(Fault::Denied)
    ));
    let members = k
        .query(
            &c,
            Query::Explore {
                walk: Walk {
                    root: reference(&k, &c, g),
                    steps: vec![Hop {
                        direction: Direction::Outgoing,
                        kind: Some(Kind::Member),
                    }],
                    repeat: false,
                },
                budget: Budget {
                    scans: 16,
                    output: 8,
                },
            },
        )
        .unwrap();
    let Fact::Link { id, .. } = members.facts[0].fact else {
        panic!()
    };
    assert!(matches!(
        write(&mut k, &c, json!([{"op":"unlink","link":id.to_string()}])),
        Err(Fault::Denied)
    ));
    assert_eq!(
        k.query(
            &c,
            Query::Owner {
                object: reference(&k, &c, 30)
            }
        )
        .unwrap()
        .decision,
        Some(Decision::Unknown)
    );
}

#[test]
fn invalid_batch_rolls_back_identifiers_graph_and_both_journals() {
    let mut k = setup(":memory:");
    let c = learner("batch");
    k.install_learner(&policy()).unwrap();
    let before = k.begin_task(&c).unwrap();
    for invalid in [
        json!({"op":"concept","id":"$idea","name":"new","basis":["21"]}),
        json!({"op":"concept","id":"$idea","name":"new","basis":["21","21"]}),
        json!({"op":"concept","id":"$idea","name":"new","basis":["21","6"]}),
        json!({"op":"relate","from":"$one","to":"6","predicate":"test"}),
        json!({"op":"unlink","link":"9"}),
        json!({"op":"concept_of","object":"21","concept":"6"}),
    ] {
        let batch = json!([{"op":"entity","id":"$one","entity":"new","name":"check"}, invalid]);
        assert!(write(&mut k, &c, batch).is_err());
        assert_eq!(before, k.stamp(&c).unwrap());
    }
    let log = k.journal(&context(c.task)).unwrap();
    assert!(log.operations.is_empty() && log.actions.is_empty());
    assert_eq!(
        k.store
            .db
            .query_row("SELECT count(*) FROM cognition_symbols", [], |r| r
                .get::<_, usize>(0))
            .unwrap(),
        0
    );
    let data = write(
        &mut k,
        &c,
        json!([
            {"op":"concept","id":"$same","name":"arbitrary","basis":["20","21"]},
            {"op":"concept_of","object":"20","concept":"$same"}
        ]),
    )
    .unwrap();
    let concept = data.touched["$same"];
    let reviewer = context(c.task);
    k.end_task(&reviewer, TaskState::Completed).unwrap();
    let verified = k.review_task(&reviewer).unwrap();
    let brief = k
        .concept_brief(&reviewer, &verified.review.at, concept)
        .unwrap();
    assert_eq!(brief["knowledge_check"]["examples"][0]["linked"], true);
    assert_eq!(brief["knowledge_check"]["examples"][1]["linked"], false);
    assert!(verified.knowledge.unwrap().paired);
    assert!(
        verified
            .review
            .findings
            .iter()
            .all(|f| matches!(f.verdict, Verdict::MissingEvidence))
    );
    // Simulate missing audit evidence in an in-memory test database.
    k.store.db.execute("DELETE FROM cognition_trace WHERE task=? AND json_extract(event,'$.tool.name')='knowledge_commit'", [c.task]).unwrap();
    assert!(!k.review_task(&reviewer).unwrap().knowledge.unwrap().paired);
    assert!(matches!(
        k.concept_brief(&reviewer, &verified.review.at, concept),
        Err(Fault::Denied)
    ));
}
