//! Bounded reviewer lookup over existing traces. Only the host can turn a
//! verified use into a procedural hint, after checking the target's receipt.
use super::*;
use serde_json::{Value, json};

/// Host only. Never serialize this structure into a tool response.
pub struct ReviewedDispatch {
    pub task: String,
    pub actor: String,
    pub policy: i64,
    pub revision: i64,
    pub dispatch: Value,
    pub registry: Value,
    pub checks: Vec<(Receipt, Value)>,
    pub receipt: Receipt,
    pub tool: String,
    pub result: Value,
}

// Limit the indexed window *before* joining. Failed attempts produce fewer
// hints instead of extending the search through unrelated tasks. An
// interpretation of a prior note or a free-form field cannot be attested by
// the Git target. Keep that use in the journal but don't recommend it.
const RECENT: &str = "
    SELECT d.task,d.actor,t.policy,d.revision,d.event,e.event,r.event,t.review,d.seq
    FROM (
        SELECT task,actor,revision,seq,event FROM cognition_trace
        WHERE json_extract(event,'$.tool.name')='dispatch'
          AND json_extract(event,'$.tool.result.use_scope')=?1
        ORDER BY seq DESC LIMIT 12
    ) d
    JOIN cognition_task t ON t.task=d.task AND t.actor=d.actor
    JOIN cognition_trace e ON e.receipt=json_extract(d.event,'$.tool.result.request')
        AND e.task=d.task AND e.actor=d.actor AND e.seq>d.seq AND e.revision=d.revision
    JOIN cognition_trace r ON r.task=d.task AND r.actor=d.actor
        AND r.seq>e.seq AND r.revision=d.revision
        AND json_extract(r.event,'$.tool.result.verified')=1
        AND json_extract(r.event,'$.tool.result.request')=e.receipt
    WHERE t.state=?2 AND t.ended<=?3 AND t.review IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM cognition_history h WHERE h.task=d.task AND h.actor=d.actor)
      AND NOT EXISTS (SELECT 1 FROM cognition_trace a
            WHERE a.task=d.task AND a.actor=d.actor AND a.seq<d.seq
            AND json_extract(a.event,'$.tool.name')='details')
    ORDER BY d.seq DESC LIMIT 12";

// A dispatch can only cite a previous receipt of the same task, identity
// and graph revision, with a matching structured tool reply.
const CHECK: &str = "
    SELECT e.event,r.event FROM cognition_trace e
    JOIN cognition_trace r ON r.task=e.task AND r.actor=e.actor AND r.revision=e.revision
        AND r.seq>e.seq AND r.seq<?4
    WHERE e.task=?1 AND e.actor=?2 AND e.revision=?3 AND e.receipt=?5
        AND json_extract(r.event,'$.tool.name')=?6
        AND json_extract(r.event,?7)=e.receipt LIMIT 1";

impl Kernel {
    /// This proves a reviewed operation, not that a person received a message.
    pub fn reviewed_dispatches(
        &self,
        reviewer: &Context<'_>,
        scope: &str,
    ) -> Outcome<Vec<ReviewedDispatch>> {
        if !valid_id(scope) {
            return Err(Fault::Invalid("use scope"));
        }
        let tx = self.store.db.unchecked_transaction()?;
        review_access(&self.access(&tx, reviewer)?.1)?;
        let mut stmt = tx.prepare(RECENT)?;
        let mut evidence = tx.prepare(CHECK)?;
        let mut rows = stmt.query(params![scope, encode(&TaskState::Completed)?, reviewer.now])?;
        let mut out = vec![];
        'candidate: while let Some(row) = rows.next()? {
            let task: String = row.get(0)?;
            let actor: String = row.get(1)?;
            let revision: i64 = row.get(3)?;
            let seq: i64 = row.get(8)?;
            let Event::Tool {
                result: dispatch, ..
            } = decode(&row.get::<_, String>(4)?)?
            else {
                continue;
            };
            let Event::Execution(receipt) = decode(&row.get::<_, String>(5)?)? else {
                continue;
            };
            let Event::Tool { name: tool, result } = decode(&row.get::<_, String>(6)?)? else {
                continue;
            };
            let report: Value = decode(&row.get::<_, String>(7)?)?;
            let (Some(findings), Some(ids)) = (
                report["review"]["findings"].as_array(),
                dispatch["fact_checks"].as_array(),
            ) else {
                continue;
            };
            let consistent = |key: &Key| {
                findings
                    .iter()
                    .any(|f| f["key"] == json!(key) && f["verdict"] == "consistent")
            };
            if ids.len() > 2
                || receipt.inspected.is_empty()
                || receipt.observed > reviewer.now
                || receipt.request != dispatch["request"]
                || result["verified"] != true
                || !receipt.inspected.iter().all(consistent)
            {
                continue;
            }
            let mut prior =
                |id: &Value, name: &str, field: &str| -> Outcome<Option<(Receipt, Value)>> {
                    let Some(request) = id.as_str() else {
                        return Ok(None);
                    };
                    let mut found = evidence
                        .query(params![task, actor, revision, seq, request, name, field])?;
                    let Some(pair) = found.next()? else {
                        return Ok(None);
                    };
                    let Event::Execution(proof) = decode(&pair.get::<_, String>(0)?)? else {
                        return Ok(None);
                    };
                    let Event::Tool { result, .. } = decode(&pair.get::<_, String>(1)?)? else {
                        return Ok(None);
                    };
                    if proof.request != request
                        || proof.observed != result["observed"]
                        || proof.observed > receipt.observed
                        || proof.initiator != receipt.initiator
                        || proof.executor != receipt.initiator
                        || proof.relay.is_some()
                    {
                        return Ok(None);
                    }
                    Ok(Some((proof, result)))
                };
            let Some((registration, registry)) = prior(
                &dispatch["registry_check"],
                "inspect_registry",
                "$.tool.result.registry_check",
            )?
            else {
                continue;
            };
            if !receipt
                .inspected
                .iter()
                .all(|k| registration.inspected.contains(k))
            {
                continue;
            }
            let mut checks = vec![];
            for id in ids {
                let Some((proof, fact)) = prior(id, "verify_fact", "$.tool.result.fact_check")?
                else {
                    continue 'candidate;
                };
                if proof.inspected.len() != 1
                    || !consistent(&proof.inspected[0])
                    || fact["known"] != true
                    || fact["value"].is_null()
                {
                    continue 'candidate;
                }
                checks.push((proof, fact));
            }
            out.push(ReviewedDispatch {
                task,
                actor,
                policy: row.get(2)?,
                revision,
                dispatch,
                registry: registry["usage"].clone(),
                checks,
                receipt,
                tool,
                result,
            });
        }
        Ok(out)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dispatch_candidates_and_evidence_use_local_indexes() {
        let temp = tempfile::tempdir().unwrap();
        let path = temp.path().join("graph.sqlite");
        let kernel = Kernel::open(path).unwrap();
        for sql in [RECENT, CHECK] {
            let mut stmt = kernel
                .store
                .db
                .prepare(&format!("EXPLAIN QUERY PLAN {sql}"))
                .unwrap();
            let mut rows = stmt.raw_query();
            let mut plan = vec![];
            while let Some(row) = rows.next().unwrap() {
                plan.push(row.get::<_, String>(3).unwrap());
            }
            if sql == RECENT {
                assert!(
                    plan.iter().any(|s| s.contains("trace_dispatch_scope")),
                    "{plan:?}"
                );
            }
            assert!(
                plan.iter()
                    .all(|s| !s.starts_with("SCAN ") || s == "SCAN d"),
                "{plan:?}"
            );
        }
    }
}
