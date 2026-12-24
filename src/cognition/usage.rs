//! Aggregate explicit decisions from the existing execution trail. Queries
//! and retries share a host-bound task ID. No counter, grant or fact is written.
use super::*;
use std::collections::BTreeSet;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "via", rename_all = "snake_case")]
pub enum ConceptUse {
    /// A deliberate request to walk a particular concept's members.
    Members { concept: Id },
    /// One concrete witness per inherited field per query. No measured values.
    Filter {
        concept: Id,
        field: String,
        member: Id,
        relation: Id,
    },
}

impl ConceptUse {
    fn concept(&self) -> Id {
        match self {
            Self::Members { concept } | Self::Filter { concept, .. } => *concept,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum LookupPurpose {
    Browse,
    Question {
        uses: Vec<ConceptUse>,
        partial: bool,
    },
}

#[derive(Debug, Serialize)]
pub struct ConceptUsage {
    pub at: Stamp,
    pub actor: String,
    /// One or more successful question lookups, counted once per task.
    pub questions: usize,
    pub used: BTreeMap<Id, usize>,
    pub unknown: Vec<String>,
}

impl Kernel {
    /// The caller specifies an authorized cohort of related tasks. A missing
    /// trail or historical lookup without usage metadata is never a zero.
    pub fn concept_usage(
        &self,
        ctx: &Context<'_>,
        actor: &str,
        tasks: &[String],
    ) -> Outcome<ConceptUsage> {
        if !valid_id(actor)
            || !(1..=256).contains(&tasks.len())
            || tasks.iter().any(|id| !valid_id(id))
        {
            return Err(Fault::Invalid("usage cohort"));
        }
        let tx = self.store.db.unchecked_transaction()?;
        let (at, p) = self.access(&tx, ctx)?;
        review_access(&p)?;
        let mut result = ConceptUsage {
            at,
            actor: actor.into(),
            questions: 0,
            used: BTreeMap::new(),
            unknown: vec![],
        };
        let mut stmt = tx.prepare(
            "SELECT event FROM cognition_trace WHERE task=? AND actor=? ORDER BY seq LIMIT 1025",
        )?;
        for task in tasks.iter().collect::<BTreeSet<_>>() {
            let mut rows = stmt.query(params![task, actor])?;
            let mut refs = BTreeSet::new();
            let mut count = 0;
            let mut observed = false;
            let mut question = false;
            let mut unknown = false;
            while let Some(row) = rows.next()? {
                count += 1;
                if count > 1024 {
                    unknown = true;
                    break;
                }
                if let Event::Lookup { purpose, .. } = decode(&row.get::<_, String>(0)?)? {
                    observed = true;
                    match purpose {
                        Some(LookupPurpose::Question { uses, partial }) => {
                            question = true;
                            unknown |= partial;
                            refs.extend(uses.iter().map(ConceptUse::concept));
                        }
                        Some(LookupPurpose::Browse) => (),
                        None => unknown = true,
                    }
                }
            }
            if !observed || unknown {
                result.unknown.push(task.clone());
            }
            if question {
                result.questions += 1;
                for id in refs {
                    *result.used.entry(id).or_default() += 1;
                }
            }
        }
        Ok(result)
    }
}
