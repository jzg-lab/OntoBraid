//! Optional host-side evidence checks. Walk the existing scoped adjacency, never
//! infer a new edge from an observation or give the caller its private contents.
use super::*;
use crate::cognition::Observation;

/// Chosen by the embedding host. Neither mode authorizes a resource operation.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum LinkPolicy {
    /// Allow a registration until there is an independent observation to check.
    WhenObserved,
    /// Stop even on a registration that has never been independently checked.
    RequireObserved,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum LinkIssue {
    Missing,
    Disputed,
    Expired,
    Future,
    Superseded,
    Withdrawn,
    Mismatch,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct LinkGap {
    pub relation: Id,
    pub reason: LinkIssue,
}

/// Counts of visible link checks on this page, including alternatives. The
/// sample is bounded. A blocked link can make the result incomplete even when
/// the traversal itself was not truncated.
#[derive(Debug, Serialize, Deserialize)]
pub struct LinkReport {
    pub policy: LinkPolicy,
    pub confirmed: usize,
    pub registered: usize,
    pub blocked: usize,
    pub gaps: Vec<LinkGap>,
    pub partial: bool,
}

#[derive(Debug, Serialize)]
pub struct CurrentAnswer {
    pub answer: Answer,
    pub evidence: LinkReport,
}

impl Kernel {
    /// Current links only. Names, attributes and whole-object observations are
    /// outside this contract. Re-query before acting, even within answer.until:
    /// a new observation can arrive without a graph revision.
    pub fn query_current(
        &mut self,
        ctx: &Context<'_>,
        request: Query,
        policy: LinkPolicy,
    ) -> Outcome<CurrentAnswer> {
        if !matches!(
            request,
            Query::Explore { .. }
                | Query::Dependencies { .. }
                | Query::Resume { .. }
                | Query::Route { .. }
                | Query::DependencyRoute { .. }
                | Query::Owner { .. }
                | Query::MaintainedBy { .. }
                | Query::Impact { .. }
                | Query::Relation { .. }
        ) {
            return Err(Fault::Invalid("current link query"));
        }
        let mut evidence = LinkReport {
            policy,
            confirmed: 0,
            registered: 0,
            blocked: 0,
            gaps: Vec::new(),
            partial: false,
        };
        let (answer, _) = self.read_scoped(ctx, request, false, Some(&mut evidence))?;
        Ok(CurrentAnswer { answer, evidence })
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum State {
    Registered,
    Confirmed,
    Blocked(LinkIssue),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Check {
    state: State,
    until: i64,
}

fn check(db: &Connection, doc: &Document, now: i64, policy: LinkPolicy) -> Outcome<Check> {
    let Fact::Link { until, .. } = doc.fact else {
        return Err(Fault::Conflict);
    };
    let mut until = until.unwrap_or(i64::MAX);
    let (raw, disputed) = db
        .prepare_cached(
            "SELECT (SELECT body FROM cognition_observation WHERE k=?1),
                EXISTS(SELECT 1 FROM cognition_dispute WHERE k=?1)",
        )?
        .query_row([doc.fact.key().encode()], |r| {
            Ok((r.get::<_, Option<String>>(0)?, r.get::<_, bool>(1)?))
        })?;
    let observed = raw.as_deref().map(decode::<Observation>).transpose()?;
    use LinkIssue::*;
    use State::*;
    let state = match observed {
        _ if disputed => Blocked(Disputed),
        _ if doc.observed > now => {
            until = until.min(doc.observed);
            Blocked(Future)
        }
        None if policy == LinkPolicy::WhenObserved => Registered,
        None => Blocked(Missing),
        Some(o) if o.observed > now => {
            until = until.min(o.observed);
            Blocked(Future)
        }
        Some(o) if o.until <= now => Blocked(Expired),
        Some(o) if o.observed < doc.observed => Blocked(Superseded),
        Some(o) => {
            until = until.min(o.until);
            match o.record {
                Edit::Put(f) if f == doc.fact => Confirmed,
                Edit::Put(_) => Blocked(Mismatch),
                Edit::Remove(_) => Blocked(Withdrawn),
            }
        }
    };
    Ok(Check { state, until })
}

pub(super) struct Prefix {
    pub(super) policy: LinkPolicy,
    version: i64,
    seen: HashMap<Id, Check>,
}

// A compact invalidation index, not a history. One row per changed link.
// Database triggers include older hosts writing through another connection.
// A newly opened workspace needs no backfill: continuations are process-local.
fn track_links(db: &Connection) -> Outcome<()> {
    db.execute_batch(
        "CREATE TABLE IF NOT EXISTS cognition_link_change(
        relation INTEGER PRIMARY KEY, tick INTEGER NOT NULL UNIQUE
    ) STRICT;",
    )?;
    for table in ["observation", "dispute"] {
        for (verb, row) in [("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")] {
            db.execute_batch(&format!(
                "CREATE TRIGGER IF NOT EXISTS changed_link_{table}_{verb}
                 AFTER {verb} ON cognition_{table}
                 WHEN json_type({row}.k,'$.link')='integer'
                 BEGIN
                   INSERT INTO cognition_link_change(relation,tick)
                   VALUES(json_extract({row}.k,'$.link'),
                          (SELECT COALESCE(MAX(tick),0)+1 FROM cognition_link_change))
                   ON CONFLICT(relation) DO UPDATE SET tick=excluded.tick;
                 END;"
            ))?;
        }
    }
    Ok(())
}

fn tick(db: &Connection) -> Outcome<i64> {
    Ok(db.query_row(
        "SELECT COALESCE(MAX(tick),0) FROM cognition_link_change",
        [],
        |row| row.get(0),
    )?)
}

pub(super) struct Checking<'a> {
    pub(super) report: &'a mut LinkReport,
    seen: HashMap<Id, Check>,
    version: Option<i64>,
}

impl<'a> Checking<'a> {
    pub(super) fn new(report: &'a mut LinkReport) -> Self {
        Self {
            report,
            seen: HashMap::new(),
            version: None,
        }
    }

    // Ordinary workspaces pay no schema or write cost. Install atomically
    // with the first checked page which actually needs a continuation.
    pub(super) fn checkpoint(self, db: &Connection) -> Outcome<Prefix> {
        let version = match self.version {
            Some(v) => v,
            None => {
                track_links(db)?;
                tick(db)?
            }
        };
        Ok(Prefix {
            policy: self.report.policy,
            version,
            seen: self.seen,
        })
    }

    pub(super) fn resume(&mut self, db: &Connection, previous: Prefix) -> Outcome<()> {
        // A refresh of a previously checked link, even a formerly blocked link,
        // invalidates the cursor. Visit the smaller of the two sets. Time and
        // graph changes are already checked at the continuation boundary.
        let version = tick(db)?;
        let writes = version - previous.version;
        if writes < 0 {
            return Err(Fault::Stale);
        }
        if writes > previous.seen.len() as i64 {
            let mut query = db.prepare_cached(
                "SELECT EXISTS(SELECT 1 FROM cognition_link_change WHERE relation=?1 AND tick>?2)",
            )?;
            for &id in previous.seen.keys() {
                if query.query_row(params![id, previous.version], |r| r.get::<_, bool>(0))? {
                    return Err(Fault::Stale);
                }
            }
        } else if writes > 0 {
            let mut query =
                db.prepare_cached("SELECT relation FROM cognition_link_change WHERE tick>?1")?;
            let mut changed = query.query([previous.version])?;
            while let Some(row) = changed.next()? {
                if previous.seen.contains_key(&row.get::<_, Id>(0)?) {
                    return Err(Fault::Stale);
                }
            }
        }
        self.seen = previous.seen;
        self.version = Some(version);
        Ok(())
    }
}

impl View<'_> {
    pub(super) fn blocked(&self) -> usize {
        self.current.as_ref().map_or(0, |c| c.report.blocked)
    }

    // Call only after scope, predicate, lifetime and scan budget checks.
    pub(super) fn usable(&mut self, doc: &Document) -> Outcome<bool> {
        let Some(current) = &mut self.current else {
            return Ok(true);
        };
        let Fact::Link { id, .. } = doc.fact else {
            return Err(Fault::Conflict);
        };
        let status = match current.seen.entry(id) {
            std::collections::hash_map::Entry::Occupied(e) => *e.get(),
            std::collections::hash_map::Entry::Vacant(e) => *e.insert(check(
                self.db,
                doc,
                self.answer.as_of,
                current.report.policy,
            )?),
        };
        self.answer.until = self.answer.until.min(status.until);
        let report = &mut current.report;
        match status.state {
            State::Confirmed => report.confirmed += 1,
            State::Registered => report.registered += 1,
            State::Blocked(reason) => {
                report.blocked += 1;
                let gap = LinkGap {
                    relation: id,
                    reason,
                };
                if !report.gaps.contains(&gap) {
                    if report.gaps.len() < 8 {
                        report.gaps.push(gap);
                    } else {
                        report.partial = true;
                    }
                }
                return Ok(false);
            }
        }
        Ok(true)
    }
}
