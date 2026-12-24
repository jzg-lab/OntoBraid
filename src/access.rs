//! A transport identity, a service grant and a ready resource are different facts.
//! Call only after authenticating the principal. A preview never grants an action.
use crate::support::valid_id;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action<'a> {
    Hostname,
    Capacity,
    Services,
    Revision(&'a str),
    Preview,
    Review,
    Publish,
}
impl<'a> Action<'a> {
    pub fn read(action: &str, project: Option<&'a str>) -> Option<Self> {
        match action {
            "hostname" => Some(Self::Hostname),
            "services" => Some(Self::Services),
            "resources" => Some(Self::Capacity),
            "project_revision" => project.filter(|id| valid_id(id)).map(Self::Revision),
            _ => None,
        }
    }
    pub fn name(&self) -> &'static str {
        match self {
            Self::Hostname => "hostname",
            Self::Services => "services",
            Self::Capacity => "resources",
            Self::Revision(_) => "project_revision",
            Self::Preview => "preview",
            Self::Review => "review",
            Self::Publish => "publish",
        }
    }
}
#[derive(Clone, Copy)]
pub struct Principal<'a> {
    pub source: &'a str,
    pub agent: &'a str,
}
pub struct Rule<'a> {
    pub principal: Principal<'a>,
    pub node: &'a str,
    pub version: u64,
    pub expires: Option<i64>,
}
impl Rule<'_> {
    pub fn admits(
        &self,
        principal: Principal<'_>,
        target: &str,
        action: Action<'_>,
        now: i64,
        floor: u64,
        grant: impl FnOnce(Action<'_>) -> bool,
    ) -> bool {
        valid_id(principal.source)
            && valid_id(principal.agent)
            && principal.source == self.principal.source
            && principal.agent == self.principal.agent
            && self.node == target
            && (valid_id(target) || (target.is_empty() && self.version == 0))
            && self.version >= floor
            && self.expires.is_none_or(|end| now < end)
            && grant(action)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn scope_does_not_follow_connectivity() {
        let who = Principal {
            source: "B",
            agent: "observer",
        };
        let rule = Rule {
            principal: who,
            node: "C",
            version: 2,
            expires: Some(20),
        };
        let services = Action::read("services", None).unwrap();
        assert_eq!(services.name(), "services");
        assert!(rule.admits(who, "C", services, 19, 2, |a| a == Action::Services));
        let grants = |a: Action<'_>| a == Action::Capacity;
        assert!(!rule.admits(who, "C", services, 19, 2, grants));
        assert!(rule.admits(who, "C", Action::Capacity, 19, 2, grants));
        assert!(!rule.admits(who, "C", Action::Capacity, 20, 2, grants));
        assert!(!rule.admits(who, "C", Action::Capacity, 19, 3, grants));
        assert!(!rule.admits(
            Principal {
                source: "B",
                agent: "other"
            },
            "C",
            Action::Capacity,
            19,
            2,
            grants
        ));
        assert!(!rule.admits(who, "C", Action::Publish, 19, 2, grants));
    }
}
