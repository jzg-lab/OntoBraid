//! Stable names are allocated by the workspace, never by a display layer.
//! Arbitrary entity types and predicates need no schema migration.
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::BTreeSet;

pub type Id = u32;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum Class {
    Entity(String),
    Group,
    Concept,
}

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Kind {
    Member,
    ConceptOf,
    HasCopy,
    HostedOn,
    Relay,
    Builds,
    Requires,
    DefaultOwner,
    Owner,
    Excluded,
    Summary,
    Related(String),
}
impl Kind {
    pub(super) fn code(&self) -> u32 {
        match self {
            Self::Member => 1,
            Self::ConceptOf => 2,
            Self::HasCopy => 3,
            Self::HostedOn => 4,
            Self::Relay => 5,
            Self::Builds => 6,
            Self::Requires => 7,
            Self::DefaultOwner => 8,
            Self::Owner => 9,
            Self::Excluded => 10,
            Self::Summary => 11,
            Self::Related(_) => 12,
        }
    }
    pub(super) fn allowed(&self, source: &Class, target: &Class) -> bool {
        use Class::*;
        match self {
            Self::Member => matches!(source, Group) && !matches!(target, Concept),
            Self::ConceptOf => matches!((source, target), (Entity(_), Concept)),
            Self::DefaultOwner | Self::Summary => {
                !matches!(source, Concept) && matches!(target, Group)
            }
            Self::Owner | Self::Excluded => {
                !matches!(source, Concept) && matches!(target, Entity(_))
            }
            Self::HasCopy => {
                matches!((source,target),(Entity(s),Entity(t)) if s=="project"&&t=="replica")
            }
            Self::HostedOn => matches!((source,target),(Entity(_),Entity(t)) if t=="device"),
            Self::Relay | Self::Builds | Self::Requires => {
                !matches!(source, Concept) && !matches!(target, Concept)
            }
            Self::Related(_) => matches!(source, Concept) == matches!(target, Concept),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum DataType {
    Text,
    Number,
    Flag,
    List,
}
impl DataType {
    pub(super) fn accepts(&self, value: &Value) -> bool {
        match self {
            Self::Text => value.is_string(),
            Self::Number => value.is_number(),
            Self::Flag => value.is_boolean(),
            Self::List => value.is_array(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Definition {
    pub meaning: String,
    pub format: DataType,
    pub unit: Option<String>,
    pub required: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Party {
    pub object: Id,
    pub role: String,
}

/// Stable key shared by placements. Order only breaks ties between peers.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Level {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub description: String,
    #[serde(default)]
    pub parents: Vec<String>,
    #[serde(default)]
    pub order: i32,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case", tag = "type", deny_unknown_fields)]
pub enum Fact {
    Level {
        level: Level,
    },
    Object {
        id: Id,
        class: Class,
        name: String,
        #[serde(default)]
        aliases: Vec<String>,
    },
    Layer {
        object: Id,
        layer: String,
    },
    Wiki {
        object: Id,
        text: String,
    },
    Define {
        object: Id,
        field: String,
        definition: Definition,
    },
    Attribute {
        object: Id,
        field: String,
        value: Value,
        unit: Option<String>,
    },
    Link {
        id: Id,
        source: Id,
        kind: Kind,
        target: Id,
        until: Option<i64>,
    },
    /// An indivisible assertion. Participation alone creates no pairwise dependencies.
    Agreement {
        id: Id,
        meaning: String,
        parties: Vec<Party>,
        condition: Option<String>,
    },
}
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Key {
    Level(String),
    Object(Id),
    Layer(Id, String),
    Wiki(Id),
    Define(Id, String),
    Attribute(Id, String),
    Link(Id),
    Agreement(Id),
}
impl Key {
    pub(super) fn encode(&self) -> String {
        serde_json::to_string(self).expect("finite scalar key")
    }
}
impl Fact {
    pub fn object(id: Id, class: Class, name: impl Into<String>) -> Self {
        Self::Object {
            id,
            class,
            name: name.into(),
            aliases: vec![],
        }
    }
    pub fn link(id: Id, source: Id, kind: Kind, target: Id) -> Self {
        Self::Link {
            id,
            source,
            kind,
            target,
            until: None,
        }
    }
    pub fn key(&self) -> Key {
        match self {
            Self::Level { level } => Key::Level(level.id.clone()),
            Self::Object { id, .. } => Key::Object(*id),
            Self::Layer { object, layer } => Key::Layer(*object, layer.clone()),
            Self::Wiki { object, .. } => Key::Wiki(*object),
            Self::Define { object, field, .. } => Key::Define(*object, field.clone()),
            Self::Attribute { object, field, .. } => Key::Attribute(*object, field.clone()),
            Self::Link { id, .. } => Key::Link(*id),
            Self::Agreement { id, .. } => Key::Agreement(*id),
        }
    }
    pub(super) fn index(&self) -> (&'static str, Id) {
        match self {
            Self::Level { .. } => ("level", 0),
            Self::Object { id, .. } => ("object", *id),
            Self::Layer { object, .. } => ("layer", *object),
            Self::Wiki { object, .. } => ("wiki", *object),
            Self::Define { object, .. } => ("define", *object),
            Self::Attribute { object, .. } => ("attribute", *object),
            Self::Link { source, .. } => ("link", *source),
            Self::Agreement { id, .. } => ("agreement", *id),
        }
    }
    pub(super) fn objects(&self) -> Vec<Id> {
        match self {
            Self::Level { .. } => vec![],
            Self::Link { source, target, .. } => vec![*source, *target],
            Self::Agreement { parties, .. } => parties.iter().map(|p| p.object).collect(),
            _ => vec![self.index().1],
        }
    }
    pub(super) fn live(&self, now: i64) -> bool {
        !matches!(self,Self::Link{until:Some(t),..} if now>=*t)
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Edit {
    Put(Fact),
    Remove(Key),
}
impl Edit {
    pub fn key(&self) -> Key {
        match self {
            Self::Put(f) => f.key(),
            Self::Remove(k) => k.clone(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Document {
    pub fact: Fact,
    pub revision: i64,
    pub observed: i64,
    pub evidence: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Delta {
    pub before: Option<Document>,
    pub after: Option<Document>,
}
impl Delta {
    pub(super) fn key(&self) -> Key {
        self.before
            .as_ref()
            .or(self.after.as_ref())
            .unwrap()
            .fact
            .key()
    }
}

/// Installed by the trusted host. No graph assertion grants access. None is
/// unrestricted for that dimension; Some(empty) discloses nothing.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Policy {
    pub subject: String,
    pub version: i64,
    pub issued: i64,
    pub until: i64,
    pub objects: Option<BTreeSet<Id>>,
    pub relations: Option<BTreeSet<Id>>,
    pub fields: Option<BTreeSet<String>>,
    pub wiki: bool,
    pub evidence: bool,
    pub write: bool,
    /// Exact records this writer may change, further restricted by read scope.
    pub editable: Option<BTreeSet<Key>>,
    pub audit: bool,
    pub confirm: bool,
}
impl Policy {
    pub fn reader(
        subject: impl Into<String>,
        version: i64,
        issued: i64,
        until: i64,
        objects: impl IntoIterator<Item = Id>,
    ) -> Self {
        Self {
            subject: subject.into(),
            version,
            issued,
            until,
            objects: Some(objects.into_iter().collect()),
            relations: Some(BTreeSet::new()),
            fields: Some(BTreeSet::new()),
            wiki: false,
            evidence: false,
            write: false,
            editable: None,
            audit: false,
            confirm: false,
        }
    }
    pub(super) fn sees(&self, id: Id) -> bool {
        self.objects.as_ref().is_none_or(|ids| ids.contains(&id))
    }
    pub(super) fn relation(&self, id: Id) -> bool {
        self.relations.as_ref().is_none_or(|ids| ids.contains(&id))
    }
    pub(super) fn allows(&self, f: &Fact) -> bool {
        let specific = match f {
            Fact::Level { .. } => self.full_topology(),
            Fact::Define { field, .. } | Fact::Attribute { field, .. } => {
                self.fields.as_ref().is_none_or(|s| s.contains(field))
            }
            Fact::Link { id, .. } | Fact::Agreement { id, .. } => self.relation(*id),
            Fact::Wiki { .. } => self.wiki,
            _ => true,
        };
        specific && f.objects().into_iter().all(|id| self.sees(id))
    }
    pub(super) fn full_topology(&self) -> bool {
        self.objects.is_none() && self.relations.is_none()
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Stamp {
    pub workspace: String,
    pub subject: String,
    pub policy: i64,
    pub revision: i64,
}
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Reference {
    pub at: Stamp,
    pub id: Id,
}
#[derive(Clone, Debug)]
pub struct Context<'a> {
    /// Supplied by the host, never from an agent request payload.
    pub subject: &'a str,
    pub task: &'a str,
    pub now: i64,
}
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Batch {
    pub at: Stamp,
    pub evidence: String,
    pub changes: Vec<Edit>,
}
