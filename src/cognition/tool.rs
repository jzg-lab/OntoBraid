//! The host binds an authenticated Context separately. This protocol cannot
//! install policies, ingest receipts, approve changes, or perform device actions.
use super::{Answer, Batch, Context, Fault, Kernel, Outcome, Preview, Query, Stamp};
use super::{Atlas, AtlasRequest, Comparison, Projection, Question, RankedLevel, Scene};
use super::{PatternReport, PatternRequest};
use serde::{Deserialize, Serialize};

/// Optional per-operation descriptions for a host building a read-only menu.
/// These are static semantics, never a grant, a workspace listing or a prompt
/// attached to each reply. Expose only the operations the host actually offers.
pub const READ_TOOL_DESCRIPTIONS_ZH: &str = include_str!("read-tools.zh.json");

#[derive(Serialize, Deserialize, Debug)]
#[serde(rename_all = "snake_case", deny_unknown_fields)]
pub enum Request {
    Stamp,
    Levels,
    Project(Projection),
    Simulate {
        batch: Batch,
        question: Question,
    },
    Read(Query),
    Map(Query),
    Atlas(AtlasRequest),
    Patterns(PatternRequest),
    PatternsWithout {
        request: PatternRequest,
        relation: super::Id,
    },
    Preview(Batch),
    Apply(Batch),
}
#[derive(Serialize, Debug)]
#[serde(rename_all = "snake_case")]
pub enum Reply {
    Stamp(Stamp),
    Levels {
        at: Stamp,
        levels: Vec<RankedLevel>,
    },
    Scene(Box<Scene>),
    Atlas(Box<Atlas>),
    Patterns(Box<PatternReport>),
    Comparison(Box<Comparison>),
    Answer(Box<Answer>),
    Mapped {
        view: Box<Answer>,
        levels: Vec<RankedLevel>,
    },
    Preview(Preview),
}
impl Kernel {
    pub fn dispatch(&mut self, ctx: &Context<'_>, request: Request) -> Outcome<Reply> {
        match request {
            Request::Stamp => self.stamp(ctx).map(Reply::Stamp),
            Request::Levels => self
                .levels(ctx)
                .map(|(at, levels)| Reply::Levels { at, levels }),
            Request::Project(q) => self.project(ctx, &q).map(|s| Reply::Scene(Box::new(s))),
            Request::Simulate { batch, question } => self
                .simulate(ctx, &batch, &question)
                .map(|s| Reply::Comparison(Box::new(s))),
            Request::Read(q) => self.query(ctx, q).map(|a| Reply::Answer(Box::new(a))),
            Request::Atlas(q) => self.atlas(ctx, &q).map(|a| Reply::Atlas(Box::new(a))),
            Request::Patterns(q) => self.patterns(ctx, &q).map(|r| Reply::Patterns(Box::new(r))),
            Request::PatternsWithout { request, relation } => self
                .patterns_without(ctx, &request, relation)
                .map(|r| Reply::Patterns(Box::new(r))),
            Request::Map(q) => {
                self.read_with_levels(ctx, q, true)
                    .map(|(view, levels)| Reply::Mapped {
                        view: Box::new(view),
                        levels,
                    })
            }
            Request::Preview(b) => self.preview(ctx, &b).map(Reply::Preview),
            Request::Apply(b) => self.apply(ctx, &b).map(Reply::Stamp),
        }
    }
    pub fn exchange(&mut self, ctx: &Context<'_>, line: &[u8]) -> serde_json::Value {
        let result = if line.len() > 1024 * 1024 {
            Err(Fault::Invalid("request size"))
        } else {
            serde_json::from_slice(line)
                .map_err(Fault::Encoding)
                .and_then(|q| self.dispatch(ctx, q))
        };
        match result {
            Ok(reply) => serde_json::json!(reply),
            Err(error) => serde_json::json!({"error":match error{
                Fault::Denied=>"denied",
                Fault::Stale=>"stale",
                Fault::Conflict=>"conflict",
                Fault::Invalid(_)|Fault::Encoding(_)=>"invalid_request",
                Fault::Confirmation=>"confirmation_required",
                Fault::Storage(_)=>"storage_unavailable",
            }}),
        }
    }
}
