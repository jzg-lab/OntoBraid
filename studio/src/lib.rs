//! Local development host. Only the terminal chooses a new, non-production
//! workspace or a temporary fixture. HTTP never opens an arbitrary path.
use ontobraid::cognition::*;
use serde_json::{Value, json};
use std::io::{self, BufRead, Read, Write};
use std::path::Path;
use std::process::{Command, Stdio};
use std::time::{SystemTime, UNIX_EPOCH};

mod fixture;
pub mod server;

fn ctx(subject: &'static str, task: &'static str, now: i64) -> Context<'static> {
    Context { subject, task, now }
}
fn now() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .expect("system time")
        .as_secs() as i64
}
fn policy(subject: &str) -> Policy {
    Policy {
        subject: subject.into(),
        version: 1,
        issued: 1,
        until: i64::MAX,
        objects: None,
        relations: None,
        fields: None,
        wiki: true,
        evidence: true,
        write: subject != "viewer",
        editable: None,
        confirm: false,
        audit: matches!(subject, "registry" | "reviewer"),
    }
}

/// The embedding development host selects the local worker directory.
pub struct Pi<'a> {
    root: &'a Path,
    port: u16,
    model: &'a str,
    pub usage: Vec<Value>,
}

impl Curator for Pi<'_> {
    fn consider(&mut self, brief: &Brief) -> Outcome<Advice> {
        self.ask(brief)
    }
    fn interpret(&mut self, brief: &PatternBrief) -> Outcome<PatternAdvice> {
        self.ask(brief)
    }
    fn place(&mut self, brief: &PlacementBrief) -> Outcome<PlacementAdvice> {
        self.ask(brief)
    }
}

impl<'a> Pi<'a> {
    pub fn new(root: &'a Path, port: u16, model: &'a str) -> Self {
        Self {
            root,
            port,
            model,
            usage: vec![],
        }
    }

    pub fn ask<T: serde::de::DeserializeOwned>(
        &mut self,
        brief: &impl serde::Serialize,
    ) -> Outcome<T> {
        let worker = self.root.join("pi/governance/curate.mjs");
        let body = serde_json::to_vec(brief)?;
        if body.len() > 65536 {
            return Err(Fault::Invalid("brief too large"));
        }
        let mut child = Command::new("node")
            .env_clear()
            .env("PATH", std::env::var_os("PATH").unwrap_or_default())
            .arg(worker)
            .arg(self.port.to_string())
            .arg(self.model)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit())
            .spawn()
            .map_err(|_| Fault::Invalid("Pi worker unavailable"))?;
        let sent = child.stdin.take().ok_or(Fault::Conflict)?.write_all(&body);
        let reply = child
            .wait_with_output()
            .map_err(|_| Fault::Invalid("Pi unavailable"))?;
        if sent.is_err() || !reply.status.success() || reply.stdout.len() > 8192 {
            return Err(Fault::Invalid(
                "Pi did not return valid advice; pending work retained",
            ));
        }
        let mut output: Value = serde_json::from_slice(&reply.stdout)?;
        self.usage.push(output["usage"].take());
        Ok(serde_json::from_value(output["advice"].take())?)
    }
}

pub fn open_workspace(directory: &str) -> Result<Kernel, Box<dyn std::error::Error>> {
    let dir = Path::new(directory);
    if std::fs::read_to_string(dir.join("workspace.kind"))? != "local-cognition-v1\n"
        || !dir.join("graph.sqlite").is_file()
    {
        return Err("expected a dedicated development workspace".into());
    }
    Ok(Kernel::open(dir.join("graph.sqlite"))?)
}

/// Run a local Studio command. The trusted caller supplies the directory
/// containing ui/ and pi/. Never accept that path from the browser.
pub async fn run(root: &Path, args: &[String]) -> Result<(), Box<dyn std::error::Error>> {
    let command = args.first().map_or("demo", String::as_str);
    const USAGE: &str = concat!(
        "expected a Studio command: demo | read-tools | serve [PORT] | sample | pattern-sample | create DIR | ingest DIR | ",
        "govern DIR LOCAL_PORT MODEL | cycle DIR LOCAL_PORT MODEL | open DIR [PORT] | query DIR [TASK] | usage DIR TASK... | ",
        "patterns DIR [CENTER...] | interpret DIR LOCAL_PORT MODEL [CENTER...]"
    );
    match (command, args) {
        ("read-tools", [_]) => println!("{READ_TOOL_DESCRIPTIONS_ZH}"),
        ("demo" | "serve", _) if args.len() <= 2 => {
            let dir = tempfile::tempdir()?;
            let path = dir.path().join("sample.sqlite");
            let mut k = Kernel::open(&path)?;
            let info = fixture::create(&mut k)?;
            k.checkpoint()?;
            drop(k);
            let mut k = Kernel::open(&path)?;
            let current = ctx("viewer", "demo", 110);
            let at = k.stamp(&current)?;
            println!("{}", json!({"sample":info,"reopened":at.revision}));
            if command == "serve" {
                let port = args
                    .get(1)
                    .map(|p| p.parse::<u16>())
                    .transpose()?
                    .unwrap_or(0);
                server::serve(root, k, info, None, port).await?;
            } else {
                let r = k.query(
                    &current,
                    Query::Details {
                        object: Reference { at, id: 21 },
                        wiki: false,
                    },
                )?;
                assert!(r.fields["月费"].value.is_none());
                println!(
                    "东京机 21 关联 {} 个概念，月费待核对。q2 原始回执已保留。",
                    r.nodes.len() - 1
                );
            }
        }
        ("sample" | "pattern-sample", [_]) => {
            let mut sample = if command == "sample" {
                fixture::sample()
            } else {
                fixture::pattern_sample()
            };
            sample.observed = now();
            sample.until = sample.observed + 3600;
            println!("{}", serde_json::to_string(&sample)?);
        }
        ("create", [_, dir]) => {
            let path = Path::new(dir);
            std::fs::create_dir(path)?;
            #[cfg(unix)]
            {
                use std::os::unix::fs::PermissionsExt;
                std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o700))?;
            }
            let mut k = Kernel::open(path.join("graph.sqlite"))?;
            for subject in ["registry", "reviewer", "viewer", "editor"] {
                k.install(&policy(subject))?
            }
            std::fs::write(path.join("workspace.kind"), "local-cognition-v1\n")?;
            println!("Created empty local development workspace.");
        }
        ("open", [_, dir] | [_, dir, _]) => {
            let k = open_workspace(dir)?;
            k.stamp(&ctx("editor", "focus", now()))?;
            let port = args
                .get(2)
                .map(|s| s.parse::<u16>())
                .transpose()?
                .unwrap_or(0);
            server::serve(root, k, Value::Null, Some(dir.clone()), port).await?;
        }
        ("ingest", [_, dir]) | ("cycle", [_, dir, _, _]) => {
            let mut data = Vec::new();
            io::stdin().lock().take(8388609).read_to_end(&mut data)?;
            if data.len() > 8388608 {
                return Err("inventory too large".into());
            }
            let input: Inventory = serde_json::from_slice(&data)?;
            let mut k = open_workspace(dir)?;
            let report = k.discover(&ctx("registry", "discovery", now()), &input)?;
            // An import may have committed even if a later read fails. The
            // optional local summary must never invite a retry of that write.
            let mut output = serde_json::to_value(&report)?;
            if !report.duplicate && report.applied > 0 && !input.links.is_empty() {
                output["discovery"] =
                    recent_summary(&mut k).unwrap_or_else(|_| json!({"available":false}));
            }
            println!("{output}");
            if command == "cycle" {
                run_governance(root, &mut k, &args[2], &args[3])?;
            }
        }
        ("govern", [_, dir, port, model]) => {
            let mut k = open_workspace(dir)?;
            run_governance(root, &mut k, port, model)?;
        }
        ("patterns", [_, dir, centers @ ..]) | ("interpret", [_, dir, _, _, centers @ ..]) => {
            let mut k = open_workspace(dir)?;
            let subject = if command == "patterns" && !centers.is_empty() {
                "viewer"
            } else {
                "reviewer"
            };
            let c = ctx(subject, "patterns", now());
            let (q, limited) = if centers.is_empty() {
                let scope = k.recent_centers(&c, 128)?;
                if scope.centers.is_empty() {
                    println!(
                        "{}",
                        json!({"scope_truncated":scope.truncated,"centers":0,"patterns":[],"calls":0})
                    );
                    return Ok(());
                }
                (
                    PatternRequest {
                        at: scope.at,
                        centers: scope.centers,
                        budget: PATTERN_BUDGET,
                    },
                    scope.truncated,
                )
            } else {
                (
                    PatternRequest {
                        at: k.stamp(&c)?,
                        centers: centers
                            .iter()
                            .map(|s| s.parse())
                            .collect::<Result<Vec<_>, _>>()?,
                        budget: PATTERN_BUDGET,
                    },
                    false,
                )
            };
            if command == "patterns" {
                let mut report = serde_json::to_value(k.patterns(&c, &q)?)?;
                report["scope_truncated"] = json!(limited);
                println!("{report}");
            } else {
                let mut pi = Pi::new(root, args[2].parse()?, &args[3]);
                let result = k.interpret_patterns(&c, &q, 4, now, &mut pi)?;
                println!(
                    "{}",
                    json!({"scope_truncated":limited,"interpretation":result,"usage":pi.usage})
                );
            }
        }
        ("usage", [_, dir, tasks @ ..]) if !tasks.is_empty() => {
            let k = open_workspace(dir)?;
            let report = k.concept_usage(&ctx("reviewer", "review", now()), "viewer", tasks)?;
            println!("{}", serde_json::to_string(&report)?);
        }
        ("query", [_, dir] | [_, dir, _]) => {
            let task = args.get(2).map_or("local", String::as_str);
            let mut k = open_workspace(dir)?;
            for line in io::stdin().lock().lines() {
                println!(
                    "{}",
                    k.exchange(
                        &Context {
                            subject: "viewer",
                            task,
                            now: now()
                        },
                        line?.as_bytes()
                    )
                );
            }
        }
        _ => return Err(USAGE.into()),
    }
    Ok(())
}

const PATTERN_BUDGET: Budget = Budget {
    scans: 16384,
    output: 192,
};
fn recent_summary(k: &mut Kernel) -> Outcome<Value> {
    let c = ctx("reviewer", "patterns", now());
    let scope = k.recent_centers(&c, 128)?;
    if scope.centers.is_empty() {
        return Ok(json!({"centers":0,"scope_truncated":scope.truncated}));
    }
    let r = k.patterns(
        &c,
        &PatternRequest {
            at: scope.at,
            centers: scope.centers,
            budget: PATTERN_BUDGET,
        },
    )?;
    Ok(
        json!({"revision":r.at.revision,"centers":r.centers,"scope_truncated":scope.truncated,
        "scanned":r.scanned,"incomplete":r.incomplete,"sampled":r.sampled,
        "patterns":r.patterns.iter().map(|p|json!({"shape":p.shape,"count":p.count})).collect::<Vec<_>>()}),
    )
}

fn run_governance(
    root: &Path,
    k: &mut Kernel,
    port: &str,
    model: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let mut pi = Pi::new(root, port.parse()?, model);
    let report = k.govern(
        &ctx("reviewer", "curation", now()),
        Limits::default(),
        now,
        &mut pi,
    )?;
    println!("{}", json!({"governance":report,"usage":pi.usage}));
    Ok(())
}
