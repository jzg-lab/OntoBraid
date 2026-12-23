//! Keep a cursor open while an old host commits observations using the old API.
use oh_my_brain::cognition::*;
use std::{path::PathBuf, process::Command};
fn main() -> Result<(), Box<dyn std::error::Error>> {
    let exe = PathBuf::from(std::env::args_os().nth(1).unwrap());
    let db = PathBuf::from(std::env::args_os().nth(2).unwrap());
    assert!(!db.exists() && !db.is_symlink());
    if exe.as_os_str() == "--tracked" || exe.as_os_str() == "--plain" {
        let mut k = Kernel::open(&db)?;
        let mut grant = Policy::reader("reader", 1, 1, 100000, []);
        grant.objects = None;
        grant.relations = None;
        grant.write = true;
        k.install(&grant)?;
        let c = Context {
            subject: "reader",
            task: "seed",
            now: 5,
        };
        let objects =
            (1..=3).map(|id| Fact::object(id, Class::Entity("node".into()), format!("entry-{id}")));
        let edges = (1..=2).map(|id| Fact::link(id, id, Kind::Requires, id + 1));
        k.apply(
            &c,
            &Batch {
                at: k.stamp(&c)?,
                changes: objects.chain(edges).map(Edit::Put).collect(),
                evidence: "seed".into(),
            },
        )?;
        let first = Query::Dependencies {
            object: Reference {
                at: k.stamp(&c)?,
                id: 1,
            },
            shared: false,
            budget: Budget {
                scans: 1,
                output: 1,
            },
        };
        let result = if exe.as_os_str() == "--tracked" {
            let page = k.query_current(&c, first, LinkPolicy::WhenObserved)?;
            assert_eq!(page.evidence.registered, 1);
            page.answer
        } else {
            k.query(&c, first)?
        };
        assert_eq!(result.facts.len(), 1);
        assert!(result.cursor.is_some());
        return Ok(());
    }
    let write = |kind: &str| {
        assert!(
            Command::new(&exe)
                .arg(kind)
                .arg(&db)
                .status()
                .unwrap()
                .success()
        )
    };
    write("init");
    let mut k = Kernel::open(&db)?;
    let c = Context {
        subject: "reader",
        task: "paths",
        now: 20,
    };
    let at = k.stamp(&c)?;
    let first = Query::Dependencies {
        object: Reference {
            at: at.clone(),
            id: 1,
        },
        shared: false,
        budget: Budget {
            scans: 1,
            output: 1,
        },
    };
    let open = |k: &mut Kernel| -> Outcome<Query> {
        let r = k.query_current(&c, first.clone(), LinkPolicy::RequireObserved)?;
        assert_eq!(r.evidence.confirmed, 1);
        Ok(Query::Resume {
            cursor: r.answer.cursor.unwrap(),
            budget: Budget {
                scans: 4,
                output: 4,
            },
        })
    };
    let resume = open(&mut k)?;
    write("unrelated");
    let next = k.query_current(&c, resume, LinkPolicy::RequireObserved)?;
    assert_eq!(next.answer.facts.len(), 1);
    let resume = open(&mut k)?;
    write("dispute");
    assert!(matches!(
        k.query_current(&c, resume, LinkPolicy::RequireObserved),
        Err(Fault::Stale)
    ));
    let r = k.query_current(&c, first.clone(), LinkPolicy::RequireObserved)?;
    assert_eq!(r.evidence.gaps[0].reason, LinkIssue::Disputed);
    write("clear");
    let resume = open(&mut k)?;
    write("withdraw");
    assert!(matches!(
        k.query_current(&c, resume, LinkPolicy::RequireObserved),
        Err(Fault::Stale)
    ));
    let r = k.query_current(&c, first, LinkPolicy::WhenObserved)?;
    assert_eq!(r.evidence.gaps[0].reason, LinkIssue::Withdrawn);
    assert_eq!(at, k.stamp(&c)?);
    println!(
        "{}",
        serde_json::json!({"previous_database":true,"unrelated":11,"dispute":"stale","cleared":true,"withdrawn":"stale","revision":at.revision})
    );
    Ok(())
}
