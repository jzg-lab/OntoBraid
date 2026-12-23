//! Append-only task trails and current, independently attested registration.
//! Receipts and observations enter from the trusted host, never from graph edits.
use super::{kernel::*, model::*};
use crate::support::valid_id;
use rusqlite::{Connection, OptionalExtension, params};
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, BTreeSet};
#[path = "tasks.rs"]
mod tasks;
pub use tasks::*;
#[path = "usage.rs"]
mod usage;
pub use usage::*;
#[path = "experience.rs"]
mod experience;
pub use experience::ReviewedDispatch;

#[derive(Debug, Serialize, Deserialize, Clone, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum Event {
    Lookup {
        objects: Vec<Id>,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        purpose: Option<LookupPurpose>,
    },
    Commit {
        evidence: String,
        confirmed: bool,
        keys: Vec<Key>,
    },
    Execution(Receipt),
    /// Host-generated, bounded result of a tool. No prompt, credentials or arguments.
    Tool {
        name: String,
        result: serde_json::Value,
    },
    /// The local host received a report explicitly selected by the model.
    /// This records neither a user prompt nor a claim of human receipt.
    Delivery {
        text: String,
        turns: usize,
        tokens: Option<u64>,
    },
}

#[derive(Debug, Serialize, Deserialize, Clone, PartialEq, Eq)]
pub struct Receipt {
    pub request: String,
    pub initiator: Id,
    pub relay: Option<Id>,
    pub executor: Id,
    pub observed: i64,
    /// Registry entries that were checked, including missing or overlooked ones.
    pub inspected: Vec<Key>,
}

#[derive(Debug, Serialize, Deserialize, Clone, PartialEq, Eq)]
pub struct Observation {
    pub record: Edit,
    pub source: String,
    pub observed: i64,
    pub until: i64,
}

#[derive(Debug, Serialize, Deserialize, Clone)]
pub struct Action {
    pub revision: i64,
    pub actor: String,
    pub at: i64,
    pub event: Event,
}
#[derive(Debug, Serialize, Deserialize, Clone)]
pub struct Operation {
    pub revision: i64,
    pub actor: String,
    pub at: i64,
    pub delta: Delta,
}
#[derive(Debug, Serialize, Default)]
pub struct Journal {
    pub operations: Vec<Operation>,
    pub actions: Vec<Action>,
}

pub(super) fn record(
    db: &Connection,
    ctx: &Context<'_>,
    revision: i64,
    event: &Event,
) -> Outcome<()> {
    let receipt = match event {
        Event::Execution(r) => Some(&r.request),
        _ => None,
    };
    db.execute(
        "INSERT INTO cognition_trace(task,actor,revision,at,event,receipt) VALUES(?,?,?,?,?,?)",
        params![
            ctx.task,
            ctx.subject,
            revision,
            ctx.now,
            encode(event)?,
            receipt
        ],
    )?;
    Ok(())
}

pub(super) fn entries(db: &Connection, task: &str) -> Outcome<Journal> {
    let mut journal = Journal::default();
    let mut changes = db.prepare(
        "SELECT revision,actor,at,delta FROM cognition_history WHERE task=? ORDER BY revision,k",
    )?;
    let mut rows = changes.query([task])?;
    while let Some(r) = rows.next()? {
        journal.operations.push(Operation {
            revision: r.get(0)?,
            actor: r.get(1)?,
            at: r.get(2)?,
            delta: decode(&r.get::<_, String>(3)?)?,
        });
    }
    let mut trail = db
        .prepare("SELECT revision,actor,at,event FROM cognition_trace WHERE task=? ORDER BY seq")?;
    let mut rows = trail.query([task])?;
    while let Some(r) = rows.next()? {
        journal.actions.push(Action {
            revision: r.get(0)?,
            actor: r.get(1)?,
            at: r.get(2)?,
            event: decode(&r.get::<_, String>(3)?)?,
        });
    }
    Ok(journal)
}

pub(super) fn review_access(p: &Policy) -> Outcome<()> {
    // A mixed log may reveal hidden locations through the old half of a
    // change. Only a workspace reviewer may see a full task journal.
    if !(p.audit && p.evidence && p.wiki && p.fields.is_none() && p.full_topology()) {
        return Err(Fault::Denied);
    }
    Ok(())
}

impl Kernel {
    /// Inspect the last N complete commits without deserializing all the
    /// lookup events in a long session. Same authorization as a full journal.
    pub fn latest_operations(&self, ctx: &Context<'_>, limit: usize) -> Outcome<Vec<Operation>> {
        if !(1..=100).contains(&limit) {
            return Err(Fault::Invalid("history size"));
        }
        let tx = self.store.db.unchecked_transaction()?;
        review_access(&self.access(&tx, ctx)?.1)?;
        let mut statement=tx.prepare(
            "SELECT revision,actor,at,delta FROM cognition_history WHERE task=?1 AND revision IN
                (SELECT DISTINCT revision FROM cognition_history WHERE task=?1 ORDER BY revision DESC LIMIT ?2)
              ORDER BY revision,k")?;
        let mut rows = statement.query(params![ctx.task, limit])?;
        let mut operations = Vec::new();
        while let Some(row) = rows.next()? {
            operations.push(Operation {
                revision: row.get(0)?,
                actor: row.get(1)?,
                at: row.get(2)?,
                delta: decode(&row.get::<_, String>(3)?)?,
            });
        }
        Ok(operations)
    }

    pub fn journal(&self, ctx: &Context<'_>) -> Outcome<Journal> {
        let tx = self.store.db.unchecked_transaction()?;
        let (_, policy) = self.access(&tx, ctx)?;
        review_access(&policy)?;
        entries(&tx, ctx.task)
    }

    /// Reviewer-only pointers to focused observations, including retracted
    /// links. Broad multi-key samples remain in their original task journals.
    pub fn recent_relation_checks(
        &self,
        ctx: &Context<'_>,
        link: Id,
        limit: usize,
    ) -> Outcome<Vec<(String, Receipt)>> {
        if !(1..=100).contains(&limit) {
            return Err(Fault::Invalid("history size"));
        }
        let tx = self.store.db.unchecked_transaction()?;
        review_access(&self.access(&tx, ctx)?.1)?;
        let mut query = tx.prepare(
            "SELECT task,event FROM cognition_trace
             WHERE receipt IS NOT NULL AND json_array_length(event,'$.execution.inspected')=1
               AND json_extract(event,'$.execution.inspected[0].link')=?1
             ORDER BY seq DESC LIMIT ?2",
        )?;
        let mut rows = query.query(params![link, limit])?;
        let mut checks = Vec::new();
        while let Some(row) = rows.next()? {
            let Event::Execution(receipt) = decode(&row.get::<_, String>(1)?)? else {
                return Err(Fault::Conflict);
            };
            checks.push((row.get(0)?, receipt));
        }
        Ok(checks)
    }

    /// Host ingestion. Idempotent replay never creates another business action.
    pub fn receipt(&mut self, ctx: &Context<'_>, receipt: Receipt) -> Outcome<bool> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        if !valid_id(&receipt.request)
            || receipt.observed > ctx.now
            || receipt.inspected.len() > 4096
        {
            return Err(Fault::Invalid("receipt"));
        }
        for id in [
            Some(receipt.initiator),
            receipt.relay,
            Some(receipt.executor),
        ]
        .into_iter()
        .flatten()
        {
            if !p.sees(id) || fetch(&tx, &Key::Object(id))?.is_none() {
                return Err(Fault::Denied);
            }
        }
        let existing = tx
            .query_row(
                "SELECT task,actor,event FROM cognition_trace WHERE receipt=?",
                [&receipt.request],
                |r| {
                    Ok((
                        r.get::<_, String>(0)?,
                        r.get::<_, String>(1)?,
                        r.get::<_, String>(2)?,
                    ))
                },
            )
            .optional()?;
        let event = Event::Execution(receipt);
        if let Some((task, actor, raw)) = existing {
            if task == ctx.task && actor == ctx.subject && decode::<Event>(&raw)? == event {
                return Ok(false);
            }
            return Err(Fault::Conflict);
        }
        record(&tx, ctx, at.revision, &event)?;
        tx.commit()?;
        Ok(true)
    }

    /// Host registry feed. A repeated arrival or an older sample does not
    /// supersede a newer observation. A tie with different facts is a conflict.
    pub fn observe(&mut self, observation: &Observation, now: i64) -> Outcome<bool> {
        self.record_observation(observation, now, None)
    }

    /// Only the authoritative writer of this key can assign its sequence.
    /// It orders changes within a second. Wall time still controls expiry.
    pub fn observe_versioned(
        &mut self,
        observation: &Observation,
        now: i64,
        sequence: i64,
    ) -> Outcome<bool> {
        if sequence < 1 {
            return Err(Fault::Invalid("sequence"));
        }
        self.record_observation(observation, now, Some(sequence))
    }

    fn record_observation(
        &mut self,
        observation: &Observation,
        now: i64,
        sequence: Option<i64>,
    ) -> Outcome<bool> {
        if observation.observed > now
            || observation.observed >= observation.until
            || !label(&observation.source)
        {
            return Err(Fault::Invalid("observation"));
        }
        let db = self.store.db.transaction()?;
        let k = observation.record.key().encode();
        // Store the ordering metadata alongside the fact. Older databases and
        // unversioned sources remain readable and retain the original tie rule.
        let mut body = serde_json::to_value(observation)?;
        if let Some(next) = sequence {
            body["sequence"] = next.into();
        }
        let previous: Option<String> = db
            .query_row(
                "SELECT body FROM cognition_observation WHERE k=?",
                [&k],
                |r| r.get(0),
            )
            .optional()?;
        if let Some(raw) = previous {
            let stored: serde_json::Value = decode(&raw)?;
            let last = stored["sequence"].as_i64();
            let old: Observation = serde_json::from_value(stored)?;
            let same = old.source == observation.source;
            let order = match (same, last, sequence) {
                // Never downgrade a versioned source via a late legacy writer.
                (true, Some(_), None) => return Ok(false),
                (true, Some(a), Some(b)) if a == b && old.record == observation.record => {
                    // Rechecking may refresh freshness, but cannot settle a
                    // disagreement between two reports with this same version.
                    if db.query_row(
                        "SELECT EXISTS(SELECT 1 FROM cognition_dispute WHERE k=?)",
                        [&k],
                        |r| r.get::<_, bool>(0),
                    )? {
                        return Ok(false);
                    }
                    observation.observed.cmp(&old.observed)
                }
                (true, Some(a), Some(b)) => b.cmp(&a),
                _ => observation.observed.cmp(&old.observed),
            };
            if order.is_eq() && old.record != observation.record {
                db.execute(
                    "INSERT OR REPLACE INTO cognition_dispute VALUES(?,?,?)",
                    params![k, observation.observed, encode(&body)?],
                )?;
                db.commit()?;
                self.invalidate_observation(&observation.record.key());
                return Err(Fault::Conflict);
            }
            // An equal legacy sample may acquire its first sequence if the
            // facts match. Never use a duplicate to clear a previous dispute.
            if order.is_eq() && same && last.is_none() && sequence.is_some() {
                db.execute(
                    "UPDATE cognition_observation SET body=? WHERE k=?",
                    params![encode(&body)?, k],
                )?;
                db.commit()?;
                self.invalidate_observation(&observation.record.key());
                return Ok(false);
            }
            if !order.is_gt() {
                return Ok(false);
            }
        }
        db.execute(
            "INSERT OR REPLACE INTO cognition_observation VALUES(?,?,?)",
            params![k, observation.observed, encode(&body)?],
        )?;
        db.execute("DELETE FROM cognition_dispute WHERE k=?", [k])?;
        db.commit()?;
        self.invalidate_observation(&observation.record.key());
        Ok(true)
    }
}

fn observation_for(db: &Connection, key: &Key) -> Outcome<Option<Observation>> {
    db.query_row(
        "SELECT body FROM cognition_observation WHERE k=?",
        [key.encode()],
        |r| r.get::<_, String>(0),
    )
    .optional()?
    .map(|s| decode(&s))
    .transpose()
}

#[derive(Debug, Serialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum Verdict {
    Disputed,
    Consistent,
    MissingEvidence,
    Expired,
    Superseded,
    Correction(Edit),
}
#[derive(Debug, Serialize)]
pub struct Finding {
    pub key: Key,
    pub verdict: Verdict,
    pub evidence: Option<String>,
    #[serde(skip)]
    seen: i64,
}
#[derive(Debug, Serialize)]
pub struct Review {
    pub at: Stamp,
    pub findings: Vec<Finding>,
}

/// A task-local sample for the data administrator. A read is not an execution
/// receipt. This separate pass can never trigger automatic reconciliation.
#[derive(Debug, Serialize)]
pub struct LinkReview {
    pub review: Review,
    pub partial: bool,
}

impl Kernel {
    /// Revisit only the gaps recorded by current-link reads for this task.
    /// Recompute findings from the latest registry, ignoring any logged verdict.
    pub fn review_link_gaps(&self, ctx: &Context<'_>) -> Outcome<LinkReview> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, policy) = self.access(&tx, ctx)?;
        review_access(&policy)?;
        let mut entries = tx.prepare(
            "SELECT revision, json_extract(event, '$.tool.result')
             FROM cognition_trace WHERE task=? AND json_extract(event, '$.tool.name')='current_links'",
        )?;
        let mut rows = entries.query([ctx.task])?;
        let mut keys = BTreeMap::new();
        let mut partial = false;
        while let Some(row) = rows.next()? {
            let seen = row.get::<_, i64>(0)?;
            let report: super::LinkReport = decode(&row.get::<_, String>(1)?)?;
            partial |= report.partial;
            for gap in report.gaps {
                let last = keys.entry(Key::Link(gap.relation)).or_insert(seen);
                *last = (*last).max(seen);
            }
        }
        let mut findings = Vec::new();
        for (key, seen) in keys {
            findings.push(Self::finding(&tx, ctx, key, seen)?);
        }
        Ok(LinkReview {
            review: Review { at, findings },
            partial,
        })
    }

    pub fn review(&self, ctx: &Context<'_>) -> Outcome<Review> {
        let tx = self.store.db.unchecked_transaction()?;
        self.review_in(&tx, ctx)
    }
    fn review_in(&self, tx: &Connection, ctx: &Context<'_>) -> Outcome<Review> {
        let (at, p) = self.access(tx, ctx)?;
        review_access(&p)?;
        let mut keys = BTreeMap::new();
        let mut operations =
            tx.prepare("SELECT k,max(revision) FROM cognition_history WHERE task=? GROUP BY k")?;
        let mut changes = operations.query([ctx.task])?;
        while let Some(row) = changes.next()? {
            keys.insert(
                decode::<Key>(&row.get::<_, String>(0)?)?,
                row.get::<_, i64>(1)?,
            );
        }
        let mut executions = tx.prepare(
            "SELECT revision,event FROM cognition_trace WHERE task=? AND receipt IS NOT NULL",
        )?;
        let mut receipts = executions.query([ctx.task])?;
        while let Some(row) = receipts.next()? {
            if let Event::Execution(r) = decode(&row.get::<_, String>(1)?)? {
                for key in r.inspected {
                    let seen = keys.entry(key).or_default();
                    *seen = (*seen).max(row.get::<_, i64>(0)?);
                }
            }
        }
        let mut findings = Vec::new();
        for (key, seen) in keys {
            findings.push(Self::finding(tx, ctx, key, seen)?);
        }
        Ok(Review { at, findings })
    }
    fn finding(tx: &Connection, ctx: &Context<'_>, key: Key, seen: i64) -> Outcome<Finding> {
        let obs = observation_for(tx, &key)?;
        let current = fetch(tx, &key)?;
        let last=tx.query_row("SELECT at,task,revision FROM cognition_history WHERE k=? ORDER BY revision DESC LIMIT 1",
                [key.encode()],|r|Ok((r.get::<_,i64>(0)?,r.get::<_,String>(1)?,r.get::<_,i64>(2)?))).optional()?;
        let disputed: bool = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM cognition_dispute WHERE k=?)",
            [key.encode()],
            |r| r.get(0),
        )?;
        let verdict = match &obs {
            _ if disputed => Verdict::Disputed,
            None => Verdict::MissingEvidence,
            Some(o) if o.until <= ctx.now || o.observed > ctx.now => Verdict::Expired,
            Some(o)
                if last.as_ref().is_some_and(|(t, task, version)| {
                    *t > o.observed || (task != ctx.task && *version > seen)
                }) =>
            {
                Verdict::Superseded
            }
            Some(o) => match (&o.record, current) {
                (Edit::Put(f), Some(d)) if *f == d.fact => Verdict::Consistent,
                (Edit::Remove(_), None) => Verdict::Consistent,
                _ => Verdict::Correction(o.record.clone()),
            },
        };
        Ok(Finding {
            key,
            verdict,
            seen,
            evidence: obs.map(|o| o.source),
        })
    }
}

impl Kernel {
    /// Apply one unambiguous registry correction. Only missing registrations
    /// and a disproved builder attribution are safe for this initial rule.
    pub fn reconcile(&mut self, ctx: &Context<'_>, key: &Key) -> Outcome<Option<Stamp>> {
        let report = self.review(ctx)?;
        let finding = report
            .findings
            .into_iter()
            .find(|f| &f.key == key)
            .ok_or(Fault::Denied)?;
        self.reconcile_finding(ctx, &finding)
    }
    fn reconcile_finding(&mut self, ctx: &Context<'_>, prior: &Finding) -> Outcome<Option<Stamp>> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        review_access(&p)?;
        let key = &prior.key;
        let finding = Self::finding(&tx, ctx, key.clone(), prior.seen)?;
        let Verdict::Correction(edit) = finding.verdict else {
            return Ok(None);
        };
        match (fetch(&tx, key)?.map(|d| d.fact), &edit) {
            (
                Some(Fact::Link {
                    kind: Kind::Builds, ..
                }),
                Edit::Remove(_),
            ) => (),
            (
                None,
                Edit::Put(Fact::Link {
                    kind: Kind::HasCopy | Kind::HostedOn | Kind::Builds,
                    ..
                }),
            ) => (),
            (
                None,
                Edit::Put(Fact::Object {
                    class: Class::Entity(t),
                    ..
                }),
            ) if t == "replica" => (),
            _ => return Err(Fault::Confirmation),
        }
        let batch = Batch {
            at,
            evidence: finding.evidence.ok_or(Fault::Conflict)?,
            changes: vec![edit],
        };
        let (at, update) = self.stage_batch(&tx, ctx, &batch, false)?;
        tx.commit()?;
        self.publish(update, &batch);
        Ok(Some(at))
    }
}

#[derive(Debug, Serialize)]
pub struct TaskReview {
    pub corrected: Vec<Key>,
    pub review: Review,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub knowledge: Option<super::KnowledgeCheck>,
}

impl Kernel {
    /// Task boundary supplied by the host. A replay only revisits unresolved
    /// observations and never sends an action to an executor.
    pub fn finish_task(&mut self, reviewer: &Context<'_>) -> Outcome<TaskReview> {
        self.finish_scoped(reviewer, None)
    }

    fn finish_scoped(
        &mut self,
        reviewer: &Context<'_>,
        fresh: Option<&BTreeSet<Key>>,
    ) -> Outcome<TaskReview> {
        // A collector that has just checked a live registry can explicitly
        // report no information. A cached observation cannot fill that gap.
        let check = |k: &Kernel| -> Outcome<Review> {
            let mut r = k.review(reviewer)?;
            if let Some(keys) = fresh {
                for f in &mut r.findings {
                    if !keys.contains(&f.key) {
                        f.verdict = Verdict::MissingEvidence;
                        f.evidence = None;
                    }
                }
            }
            Ok(r)
        };
        let first = check(self)?;
        let mut corrected = Vec::new();
        // Object keys precede links. A missing endpoint or an uncertain change
        // stays in the report and must not prevent unrelated corrections.
        for finding in &first.findings {
            if !matches!(finding.verdict, Verdict::Correction(_)) {
                continue;
            }
            match self.reconcile_finding(reviewer, finding) {
                Ok(Some(_)) => corrected.push(finding.key.clone()),
                Ok(None) | Err(Fault::Confirmation | Fault::Invalid(_) | Fault::Conflict) => (),
                Err(error) => return Err(error),
            }
        }
        let review = if corrected.is_empty() {
            first
        } else {
            check(self)?
        };
        Ok(TaskReview {
            corrected,
            review,
            knowledge: None,
        })
    }

    /// Build a compensating change from immutable history. The caller still
    /// goes through normal preview, version checks and confirmation gates.
    pub fn reversal(&self, ctx: &Context<'_>, revision: i64) -> Outcome<Batch> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        review_access(&p)?;
        if !p.write {
            return Err(Fault::Denied);
        }
        let mut changes = Vec::new();
        let mut stmt = tx.prepare(
            "SELECT k,delta FROM cognition_history WHERE task=? AND revision=? ORDER BY k",
        )?;
        let mut rows = stmt.query(params![ctx.task, revision])?;
        while let Some(row) = rows.next()? {
            let key: String = row.get(0)?;
            let d: Delta = decode(&row.get::<_, String>(1)?)?;
            let later: bool = tx.query_row(
                "SELECT EXISTS(SELECT 1 FROM cognition_history WHERE k=? AND revision>?)",
                params![key, revision],
                |r| r.get(0),
            )?;
            if later || fetch(&tx, &d.key())? != d.after {
                return Err(Fault::Stale);
            }
            if p.editable.as_ref().is_some_and(|s| !s.contains(&d.key())) {
                return Err(Fault::Denied);
            }
            let edit = match d.before {
                Some(doc) => Edit::Put(doc.fact),
                None if matches!(d.key(), Key::Object(_)) => {
                    return Err(Fault::Invalid("stable identity"));
                }
                None => Edit::Remove(d.key()),
            };
            changes.push(edit);
        }
        if changes.is_empty() {
            return Err(Fault::Denied);
        }
        Ok(Batch {
            at,
            evidence: format!("reversal #{revision}"),
            changes,
        })
    }
}

#[cfg(test)]
mod observation_tests {
    use super::*;

    fn sample(observed: i64, present: bool) -> Observation {
        Observation {
            record: if present {
                Edit::Put(Fact::link(52, 23, Kind::Builds, 1))
            } else {
                Edit::Remove(Key::Link(52))
            },
            observed,
            source: "registry".into(),
            until: observed + 60,
        }
    }

    fn disputed(k: &Kernel) -> bool {
        k.store
            .db
            .query_row("SELECT EXISTS(SELECT 1 FROM cognition_dispute)", [], |r| {
                r.get(0)
            })
            .unwrap()
    }

    #[test]
    fn source_order_persists_and_equal_version_disputes_need_new_evidence() {
        let tmp = tempfile::tempdir().unwrap();
        let path = tmp.path().join("graph.sqlite");
        let mut k = Kernel::open(&path).unwrap();
        assert!(k.observe_versioned(&sample(10, true), 10, 0).is_err());
        assert!(k.observe_versioned(&sample(11, true), 10, 1).is_err());
        assert!(k.observe_versioned(&sample(10, true), 10, 1).unwrap());
        assert!(k.observe_versioned(&sample(10, false), 10, 2).unwrap());
        assert!(!disputed(&k));
        drop(k);
        let mut k = Kernel::open(&path).unwrap();
        assert!(!k.observe_versioned(&sample(11, true), 11, 1).unwrap());
        assert!(!k.observe(&sample(11, true), 11).unwrap());
        assert!(matches!(
            k.observe_versioned(&sample(11, true), 11, 2),
            Err(Fault::Conflict)
        ));
        assert!(!k.observe_versioned(&sample(12, false), 12, 2).unwrap());
        assert!(disputed(&k));
        assert!(k.observe_versioned(&sample(10, true), 12, 3).unwrap());
        assert!(!disputed(&k));
        assert!(k.observe_versioned(&sample(13, true), 13, 3).unwrap());
        assert_eq!(
            observation_for(&k.store.db, &Key::Link(52)).unwrap(),
            Some(sample(13, true))
        );
    }

    #[test]
    fn sequences_are_not_comparable_across_sources() {
        let tmp = tempfile::tempdir().unwrap();
        let mut k = Kernel::open(tmp.path().join("graph.sqlite")).unwrap();
        assert!(k.observe(&sample(5, true), 5).unwrap());
        assert!(matches!(
            k.observe(&sample(5, false), 5),
            Err(Fault::Conflict)
        ));
        assert!(!k.observe_versioned(&sample(5, true), 5, 1).unwrap());
        assert!(disputed(&k));
        assert!(k.observe_versioned(&sample(5, false), 5, 2).unwrap());
        assert!(!disputed(&k));
        let mut other = sample(5, true);
        other.source = "other".into();
        assert!(matches!(
            k.observe_versioned(&other, 5, 99),
            Err(Fault::Conflict)
        ));
        assert!(disputed(&k));
    }
}
