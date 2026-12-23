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

    // SQLite data_version excludes commits on this connection. Drop only
    // continuations which have already made a decision about this link.
    pub(in crate::cognition) fn invalidate_observation(&mut self, key: &Key) {
        if let Key::Link(id) = key {
            self.cursors.retain(|_, state| {
                state
                    .prefix
                    .as_ref()
                    .is_none_or(|p| !p.seen.contains_key(id))
            });
        }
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

pub(super) struct Checking<'a> {
    pub(super) report: &'a mut LinkReport,
    pub(super) prefix: Prefix,
}

impl<'a> Checking<'a> {
    pub(super) fn new(db: &Connection, report: &'a mut LinkReport) -> Outcome<Self> {
        let version = db.query_row("PRAGMA data_version", [], |r| r.get(0))?;
        let prefix = Prefix {
            policy: report.policy,
            version,
            seen: HashMap::new(),
        };
        Ok(Self { report, prefix })
    }

    pub(super) fn resume(&mut self, db: &Connection, now: i64, previous: Prefix) -> Outcome<()> {
        // Another connection wrote something. Only recheck the visible prefix,
        // including skipped links which could have become usable. This keeps
        // unrelated writes from forcing a restart.
        if self.prefix.version != previous.version {
            for (&id, &expected) in &previous.seen {
                let doc = fetch(db, &Key::Link(id))?.ok_or(Fault::Stale)?;
                if check(db, &doc, now, self.prefix.policy)? != expected {
                    return Err(Fault::Stale);
                }
            }
        }
        self.prefix.seen = previous.seen;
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
        let status = match current.prefix.seen.entry(id) {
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
