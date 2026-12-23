//! Optional host-only interpretation. The worker sees a few witnesses and
//! short notes, never a raw graph, an edit capability or a full journal.
use super::*;
use crate::cognition::{Pattern, PatternRequest, Shape};

const SAMPLE: usize = 5;
type Citation = (Id, i64);
type Signature = (String, Shape, Vec<Citation>, String);

#[derive(Debug, Serialize)]
pub struct PatternBrief {
    pub pattern: Pattern,
    pub notes: BTreeMap<Id, String>,
    pub concepts: BTreeMap<Id, Vec<String>>,
    pub may_propose: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(tag = "action", rename_all = "snake_case", deny_unknown_fields)]
pub enum PatternAdvice {
    Keep {
        reason: String,
    },
    Check {
        object: Id,
        question: String,
    },
    Wiki {
        object: Id,
        text: String,
        reason: String,
    },
    Propose {
        name: String,
        meaning: String,
        check: String,
    },
}

#[derive(Debug, Serialize)]
pub struct Interpretation {
    pub shape: Shape,
    pub links: Vec<Id>,
    pub advice: PatternAdvice,
}

#[derive(Debug, Default, Serialize)]
pub struct Interpretations {
    pub calls: usize,
    pub reused: usize,
    pub incomplete: bool,
    pub sampled: bool,
    pub pending: usize,
    pub decisions: Vec<Interpretation>,
}

pub(super) fn pattern_subject(raw: &str) -> Outcome<String> {
    let (_, shape, links, _): Signature = decode(raw)?;
    let ids = links
        .iter()
        .map(|(id, _)| format!("#{id}"))
        .collect::<Vec<_>>()
        .join("、");
    Ok(format!(
        "局部共性 · {} / {} · {ids}",
        shape.center, shape.neighbor
    ))
}

impl PatternAdvice {
    fn describe(&self, brief: &PatternBrief) -> Outcome<(&'static str, String)> {
        let center = |id: &Id| brief.pattern.examples.iter().any(|e| e.center.id == *id);
        let valid = |s: &str| label(s) && s.chars().count() <= 60;
        match self {
            Self::Keep { reason } if valid(reason) => Ok(("kept", reason.clone())),
            Self::Check { object, question } if center(object) && valid(question) => {
                Ok(("check", format!("对象 #{object} · {question}")))
            }
            Self::Wiki {
                object,
                text,
                reason,
            } if center(object) && valid(text) && valid(reason) && text != reason => {
                Ok(("wiki", format!("对象 #{object} · {text}（{reason}）")))
            }
            Self::Propose {
                name,
                meaning,
                check,
            } if brief.may_propose
                && valid(name)
                && valid(meaning)
                && valid(check)
                && explanation(meaning, check)
                && name != &brief.pattern.shape.center =>
            {
                Ok(("proposed", format!("{name} · {meaning} · {check}")))
            }
            _ => Err(Fault::Invalid("pattern advice")),
        }
    }
}

impl Kernel {
    fn pattern_brief(
        &self,
        ctx: &Context<'_>,
        q: &PatternRequest,
        p: &Pattern,
        until: &mut i64,
    ) -> Outcome<(PatternBrief, String, Vec<Id>)> {
        let tx = self.store.db.unchecked_transaction()?;
        let (at, policy) = self.access(&tx, ctx)?;
        authorized(&policy)?;
        if at != q.at || ctx.now >= *until {
            return Err(Fault::Stale);
        }
        let mut pattern = p.clone();
        pattern.examples.truncate(SAMPLE);
        let mut notes = BTreeMap::new();
        let mut concepts = BTreeMap::new();
        let mut refs = vec![];
        let mut linked = tx.prepare(
            "SELECT id,target FROM graph_edge WHERE source=? AND kind=? ORDER BY target,id LIMIT 4",
        )?;
        for example in &mut pattern.examples {
            let id = example.center.id;
            example.center.name.clear();
            example.neighbors.truncate(2);
            for witness in &mut example.neighbors {
                witness.node.name.clear();
            }
            for witness in &example.neighbors {
                let doc = fetch(&tx, &Key::Link(witness.relation))?.ok_or(Fault::Stale)?;
                if !doc.fact.live(ctx.now) {
                    return Err(Fault::Stale);
                }
                refs.push((witness.relation, doc.revision));
            }
            if let Some(Document {
                fact: Fact::Wiki { text, .. },
                ..
            }) = fetch(&tx, &Key::Wiki(id))?
            {
                let mut summary: String = text.chars().take(100).collect();
                if summary.len() < text.len() {
                    summary.push('…')
                }
                notes.insert(id, summary);
            }
            let mut names = Vec::new();
            for row in linked.query_map(params![id, Kind::ConceptOf.code()], |r| {
                Ok((r.get::<_, Id>(0)?, r.get::<_, Id>(1)?))
            })? {
                let (edge, target) = row?;
                if let Some((Some(end), _)) = self.guards.get(&edge) {
                    if *end <= ctx.now {
                        continue;
                    }
                    *until = (*until).min(*end);
                }
                names.push(object(&tx, target)?.name);
            }
            if !names.is_empty() {
                concepts.insert(id, names);
            }
        }
        let brief = PatternBrief {
            may_propose: pattern.examples.len() >= SAMPLE,
            pattern,
            notes,
            concepts,
        };
        let body = encode(&brief)?;
        if body.len() > 12288 {
            return Err(Fault::Invalid("pattern brief size"));
        }
        use ring::digest::{SHA256, digest};
        let fingerprint = crate::support::hex(digest(&SHA256, body.as_bytes()).as_ref());
        let key = encode(&("pattern", &p.shape, &refs, fingerprint))?;
        Ok((brief, key, refs.iter().map(|(id, _)| *id).collect()))
    }

    /// One independent decision per shape. A failed call leaves the current
    /// candidate retryable. Prior decisions are not graph facts.
    pub fn interpret_patterns(
        &mut self,
        ctx: &Context<'_>,
        q: &PatternRequest,
        calls: usize,
        mut now: impl FnMut() -> i64,
        curator: &mut impl Curator,
    ) -> Outcome<Interpretations> {
        if calls > 8 {
            return Err(Fault::Invalid("pattern call limit"));
        }
        let mut tick = ctx.clone();
        tick.now = tick.now.max(now());
        authorized(&self.access(&self.store.db, &tick)?.1)?;
        let report = self.patterns(&tick, q)?;
        let mut result = Interpretations {
            incomplete: !report.incomplete.is_empty(),
            sampled: report.sampled,
            ..Default::default()
        };
        if result.incomplete {
            return Ok(result);
        }
        for pattern in report.patterns {
            if result.calls >= calls {
                result.pending += 1;
                continue;
            }
            tick.now = tick.now.max(now());
            let mut until = report.until;
            let (brief, signature, links) = self.pattern_brief(&tick, q, &pattern, &mut until)?;
            if reviewed(&self.store.db, &signature)? {
                result.reused += 1;
                continue;
            }
            let advice = curator.interpret(&brief)?;
            result.calls += 1;
            tick.now = tick.now.max(now());
            let tx = self.store.db.unchecked_transaction()?;
            let (at, policy) = self.access(&tx, &tick)?;
            authorized(&policy)?;
            if at != q.at || tick.now >= until {
                return Err(Fault::Stale);
            }
            let (action, description) = advice.describe(&brief)?;
            if !reviewed(&tx, &signature)? {
                tx.execute("INSERT INTO cognition_reviews(task,actor,at,signature,revision,outcome,note) VALUES(?,?,?,?,?,?,?)",
                    params![ctx.task,ctx.subject,tick.now,signature,at.revision,action,description])?;
                result.decisions.push(Interpretation {
                    shape: pattern.shape,
                    links,
                    advice,
                });
            }
            tx.commit()?;
        }
        Ok(result)
    }
}

fn reviewed(db: &Connection, signature: &str) -> Outcome<bool> {
    Ok(db
        .prepare_cached("SELECT 1 FROM cognition_reviews WHERE signature=? LIMIT 1")?
        .exists([signature])?)
}
