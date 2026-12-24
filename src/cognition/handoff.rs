//! Host-side handoff to the existing revision service. Callers must supply a
//! fresh trusted registration and an independently authenticated service rule.
//! The graph contains no paths, credentials, or authority to perform a read.
use super::{Direction, kernel::*, model::*};
use crate::{
    access::{Action, Principal, Rule},
    support::valid_id,
};
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Eq, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Registration {
    pub project: Id,
    pub replica: Id,
    pub host: Id,
    pub node: String,
    pub generation: u64,
    /// Target-local registered project name; unique even for co-located copies.
    pub service_key: String,
    pub version: u64,
    pub until: i64,
}

#[derive(Debug, Clone, Eq, PartialEq, Serialize)]
pub struct Selection {
    pub reference: Reference,
    pub registration: Registration,
    pub until: i64,
}

pub struct ReadCheck<'a> {
    pub principal: Principal<'a>,
    pub rule: Rule<'a>,
    pub floor: u64,
    /// Granted keys come from the current service policy, never from the graph.
    pub granted: &'a [String],
}
impl Kernel {
    pub fn select(
        &self,
        ctx: &Context<'_>,
        reference: &Reference,
        current: &Registration,
    ) -> Outcome<Selection> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        if reference.at != at
            || current.replica != reference.id
            || ctx.now >= current.until
            || current.version == 0
            || current.generation == 0
            || !valid_id(&current.node)
            || !valid_id(&current.service_key)
        {
            return Err(Fault::Stale);
        }
        let mut until = p.until.min(current.until);
        for (dir, kind, expected) in [
            (Direction::Incoming, Kind::HasCopy, current.project),
            (Direction::Outgoing, Kind::HostedOn, current.host),
        ] {
            let mut found = false;
            let neighbors = self
                .store
                .graph
                .neighbors(reference.id, dir, Some(kind.code()))?
                .ok_or(Fault::Denied)?;
            for edge in neighbors.iter() {
                let doc = fetch(&tx, &Key::Link(edge.relation))?.ok_or(Fault::Conflict)?;
                if !doc.fact.live(ctx.now) {
                    continue;
                }
                if !p.allows(&doc.fact) || edge.node != expected {
                    return Err(Fault::Denied);
                }
                if let Fact::Link { until: Some(t), .. } = doc.fact {
                    until = until.min(t)
                }
                found = true;
            }
            if !found {
                return Err(Fault::Denied);
            }
        }
        Ok(Selection {
            reference: reference.clone(),
            registration: current.clone(),
            until,
        })
    }
    /// Host preflight only. The actual target still checks identity and generation.
    pub fn recheck_read(
        &self,
        ctx: &Context<'_>,
        prior: &Selection,
        current: &Registration,
        check: ReadCheck<'_>,
    ) -> Outcome<()> {
        if ctx.now >= prior.until || self.select(ctx, &prior.reference, current)? != *prior {
            return Err(Fault::Stale);
        }
        let ok=check.principal.agent==ctx.subject&&check.rule.admits(
            check.principal,&current.node,Action::Revision(&current.service_key),ctx.now,check.floor,
            |action|matches!(action,Action::Revision(key) if check.granted.iter().any(|s|s==key)));
        if !ok {
            return Err(Fault::Denied);
        }
        Ok(())
    }
}
