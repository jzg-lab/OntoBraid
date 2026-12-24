//! The host owns task boundaries. This is an index over the two journals,
//! not permission to read another subject's history or to retry an operation.
use super::*;
use serde_json::Value;

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum TaskState {
    Running,
    Completed,
    Incomplete,
    Interrupted,
}

#[derive(Debug, Serialize)]
pub struct TaskEntry {
    pub task: String,
    pub actor: String,
    pub started: i64,
    pub ended: Option<i64>,
    pub state: TaskState,
    pub last_tool: Option<String>,
    pub review: Option<Value>,
}

impl Kernel {
    pub fn begin_task(&self, ctx: &Context<'_>) -> Outcome<Stamp> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, _) = self.access(&tx, ctx)?;
        if tx.execute(
            "INSERT OR IGNORE INTO cognition_task(task,actor,policy,started,state)
             SELECT ?1,?2,?3,?4,?5 WHERE NOT EXISTS(SELECT 1 FROM cognition_trace WHERE task=?1)",
            params![
                ctx.task,
                ctx.subject,
                at.policy,
                ctx.now,
                encode(&TaskState::Running)?
            ],
        )? != 1
        {
            return Err(Fault::Conflict);
        }
        tx.commit()?;
        Ok(at)
    }

    /// A host supplies only the structured result it actually returned.
    /// This method is deliberately absent from Request / dispatch.
    pub fn trace_tool(&self, ctx: &Context<'_>, name: &str, result: Value) -> Outcome<()> {
        if !valid_id(name) || !result.is_object() || encode(&result)?.len() > 32768 {
            return Err(Fault::Invalid("tool event"));
        }
        let tx = self.store.db.unchecked_transaction()?;
        let (at, _) = self.access(&tx, ctx)?;
        let active: bool = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM cognition_task WHERE task=? AND actor=? AND policy=? AND ended IS NULL)",
            params![ctx.task,ctx.subject,at.policy],|r|r.get(0)
        )?;
        if !active {
            return Err(Fault::Denied);
        }
        record(
            &tx,
            ctx,
            at.revision,
            &Event::Tool {
                name: name.into(),
                result,
            },
        )?;
        tx.commit()?;
        Ok(())
    }

    pub fn trace_delivery(
        &self,
        ctx: &Context<'_>,
        text: String,
        turns: usize,
        tokens: Option<u64>,
    ) -> Outcome<()> {
        if text.trim().is_empty() || text.len() > 16384 || !(1..=16).contains(&turns) {
            return Err(Fault::Invalid("assistant report"));
        }
        let tx = self.store.db.unchecked_transaction()?;
        let (at, _) = self.access(&tx, ctx)?;
        let valid: bool = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM cognition_task WHERE task=?1 AND actor=?2 AND policy=?3
                AND state=?4 AND ended<=?5 AND NOT EXISTS(SELECT 1 FROM cognition_trace
                    WHERE task=?1 AND json_type(event,'$.delivery')='object'))",
            params![
                ctx.task,
                ctx.subject,
                at.policy,
                encode(&TaskState::Completed)?,
                ctx.now
            ],
            |r| r.get(0),
        )?;
        if !valid {
            return Err(Fault::Denied);
        }
        record(
            &tx,
            ctx,
            at.revision,
            &Event::Delivery {
                text,
                turns,
                tokens,
            },
        )?;
        tx.commit()?;
        Ok(())
    }

    /// End a task even if its front-end grant just expired. Review has its
    /// own identity and transaction. A failed review never changes the outcome.
    pub fn end_task(&self, reviewer: &Context<'_>, state: TaskState) -> Outcome<()> {
        if state == TaskState::Running {
            return Err(Fault::Invalid("task state"));
        }
        let tx = self.store.db.unchecked_transaction()?;
        review_access(&self.access(&tx, reviewer)?.1)?;
        if tx.execute(
            "UPDATE cognition_task SET ended=?1,state=?2 WHERE task=?3 AND started<=?1 AND ended IS NULL",
            params![reviewer.now,encode(&state)?,reviewer.task],
        )? != 1 {
            return Err(Fault::Conflict);
        }
        tx.commit()?;
        Ok(())
    }

    /// An explicit recheck can resolve a prior evidence gap. Never execute a
    /// business operation here. Corrections are independently journalled.
    pub fn review_task(&mut self, reviewer: &Context<'_>) -> Outcome<TaskReview> {
        self.save_review(reviewer, None)
    }

    /// Restrict automatic fixes to entries independently observed during
    /// this check. The collector must hold its registry snapshot throughout.
    pub fn review_current(
        &mut self,
        reviewer: &Context<'_>,
        keys: &BTreeSet<Key>,
    ) -> Outcome<TaskReview> {
        self.save_review(reviewer, Some(keys))
    }
    fn save_review(
        &mut self,
        reviewer: &Context<'_>,
        keys: Option<&BTreeSet<Key>>,
    ) -> Outcome<TaskReview> {
        let row = self.task_entry(reviewer)?;
        if row.ended.is_none_or(|end| end > reviewer.now) {
            return Err(Fault::Conflict);
        }
        let mut report = self.finish_scoped(reviewer, keys)?;
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, reviewer)?;
        review_access(&p)?;
        if at != report.review.at {
            return Err(Fault::Stale);
        }
        // Rebuild from the append-only log. A second check (or a restart
        // after committing a correction) must not erase the earlier repair.
        let mut corrected = BTreeSet::new();
        let mut changes =
            tx.prepare("SELECT DISTINCT k FROM cognition_history WHERE task=? AND actor=?")?;
        for key in changes.query_map(params![reviewer.task, reviewer.subject], |r| {
            r.get::<_, String>(0)
        })? {
            corrected.insert(decode::<Key>(&key?)?);
        }
        drop(changes);
        report.corrected = corrected.into_iter().collect();
        report.knowledge = super::super::knowledge::check_task(&tx, reviewer.task)?;
        if let Some(check) = &report.knowledge {
            for finding in &mut report.review.findings {
                if check.superseded.contains(&finding.key) {
                    finding.verdict = Verdict::Superseded;
                }
            }
        }
        tx.execute(
            "UPDATE cognition_task SET review=? WHERE task=?",
            params![encode(&report)?, reviewer.task],
        )?;
        tx.commit()?;
        Ok(report)
    }

    pub fn task_entry(&self, reviewer: &Context<'_>) -> Outcome<TaskEntry> {
        self.task_entries(reviewer, Some(reviewer.task), 1)?
            .pop()
            .ok_or(Fault::Denied)
    }

    /// A note is attached to this exact pending finding. It cannot be
    /// consumed as a fact or become evidence for an automatic correction.
    pub fn review_note(&self, ctx: &Context<'_>, key: &Key) -> Outcome<Option<String>> {
        self.task_note(ctx, key, None)
    }
    pub fn note_pending(
        &self,
        ctx: &Context<'_>,
        key: &Key,
        at: &Stamp,
        note: &str,
    ) -> Outcome<()> {
        if !label(note) {
            return Err(Fault::Invalid("review note"));
        }
        self.task_note(ctx, key, Some((at, note)))?;
        Ok(())
    }
    fn task_note(
        &self,
        ctx: &Context<'_>,
        key: &Key,
        write: Option<(&Stamp, &str)>,
    ) -> Outcome<Option<String>> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        review_access(&p)?;
        let raw: Option<String> = tx
            .query_row(
                "SELECT review FROM cognition_task WHERE task=? AND ended IS NOT NULL",
                [ctx.task],
                |r| r.get(0),
            )
            .optional()?
            .flatten();
        let data: Value = decode(raw.as_deref().ok_or(Fault::Denied)?)?;
        let review = &data["review"];
        let fact = serde_json::to_value(key)?;
        let pending = review["findings"].as_array().and_then(|rows| {
            rows.iter().find(|f| {
                f["key"] == fact
                    && matches!(f["verdict"].as_str(), Some("missing_evidence" | "disputed"))
            })
        });
        let Some(finding) = pending else {
            return if write.is_none() {
                Ok(None)
            } else {
                Err(Fault::Stale)
            };
        };
        let stamped: Stamp = serde_json::from_value(review["at"].clone())?;
        let signature = encode(&("task_check", key, &finding["verdict"]))?;
        let old: Option<String> = tx.query_row(
            "SELECT note FROM cognition_reviews WHERE signature=? AND task=? AND revision=? ORDER BY id DESC LIMIT 1",
            params![signature,ctx.task,stamped.revision], |r| r.get(0)).optional()?;
        if let Some((expected, note)) = write {
            if !p.write {
                return Err(Fault::Denied);
            }
            if expected != &at || at != stamped {
                return Err(Fault::Stale);
            }
            if old.is_none() {
                tx.execute(
                    "INSERT INTO cognition_reviews(task,actor,at,signature,revision,outcome,note)
                     VALUES(?,?,?,?,?,'check',?)",
                    params![ctx.task, ctx.subject, ctx.now, signature, at.revision, note],
                )?;
                tx.commit()?;
            }
        }
        Ok(old)
    }
    pub fn recent_tasks(&self, reviewer: &Context<'_>, limit: usize) -> Outcome<Vec<TaskEntry>> {
        self.task_entries(reviewer, None, limit)
    }

    /// A new independent observation can revisit the latest change to this
    /// exact key. Never reach back past a different task's newer decision.
    pub fn pending_change(&self, reviewer: &Context<'_>, key: &Key) -> Outcome<Option<String>> {
        let tx = self.store.db.unchecked_transaction()?;
        review_access(&self.access(&tx, reviewer)?.1)?;
        let task: Option<String> = tx
            .query_row(
                "SELECT task FROM cognition_history WHERE k=? ORDER BY revision DESC LIMIT 1",
                [key.encode()],
                |row| row.get(0),
            )
            .optional()?;
        let Some(task) = task else { return Ok(None) };
        let report: Option<Option<String>> = tx
            .query_row(
                "SELECT review FROM cognition_task WHERE task=? AND ended IS NOT NULL",
                [&task],
                |r| r.get(0),
            )
            .optional()?;
        let pending = match report {
            None => false,
            Some(None) => true,
            Some(Some(body)) => {
                let value: Value = decode(&body)?;
                let selected = serde_json::to_value(key)?;
                value["review"]["findings"].as_array().is_some_and(|rows| {
                    rows.iter().any(|row| {
                        row["key"] == selected
                            && matches!(
                                row["verdict"].as_str(),
                                Some("missing_evidence" | "disputed" | "expired")
                            )
                    })
                })
            }
        };
        Ok(pending.then_some(task))
    }
    fn task_entries(
        &self,
        reviewer: &Context<'_>,
        key: Option<&str>,
        limit: usize,
    ) -> Outcome<Vec<TaskEntry>> {
        if !(1..=100).contains(&limit) {
            return Err(Fault::Invalid("task count"));
        }
        let tx = self.store.db.unchecked_transaction()?;
        review_access(&self.access(&tx, reviewer)?.1)?;
        let mut stmt = tx.prepare(
            "SELECT task,actor,started,ended,state,review,
             (SELECT json_extract(t.event,'$.tool.name') FROM cognition_trace t
              WHERE t.task=cognition_task.task AND json_type(t.event,'$.tool.name')='text'
              ORDER BY t.seq DESC LIMIT 1) FROM cognition_task
            WHERE ?1 IS NULL OR task=?1 ORDER BY started DESC,rowid DESC LIMIT ?2",
        )?;
        let mut rows = stmt.query(params![key, limit])?;
        let mut entries = Vec::new();
        while let Some(row) = rows.next()? {
            entries.push(TaskEntry {
                task: row.get(0)?,
                actor: row.get(1)?,
                started: row.get(2)?,
                ended: row.get(3)?,
                state: decode(&row.get::<_, String>(4)?)?,
                last_tool: row.get(6)?,
                review: row
                    .get::<_, Option<String>>(5)?
                    .map(|raw| decode(&raw))
                    .transpose()?,
            });
        }
        Ok(entries)
    }
}
