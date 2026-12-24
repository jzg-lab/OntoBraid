//! Same-origin loopback bridge. Only the launching terminal can choose an
//! existing development workspace. No grant, model or observation routes.
use super::*;
use axum::{
    Json, Router,
    extract::{DefaultBodyLimit, State},
    http::{HeaderMap, StatusCode, header},
    response::{Html, IntoResponse},
    routing::{get, post},
};
use std::sync::{Arc, Mutex};

struct App {
    handle: Box<Handler>,
    host: String,
    key: Option<String>,
    html: String,
}
type Shared = Arc<App>;
type Handler = dyn Fn(Value) -> Result<Value, StatusCode> + Send + Sync;

fn same_origin(app: &App, h: &HeaderMap, post: bool) -> Result<(), StatusCode> {
    if h.get(header::HOST).and_then(|v| v.to_str().ok()) != Some(&app.host)
        || post
            && h.get(header::ORIGIN).and_then(|v| v.to_str().ok())
                != Some(format!("http://{}", app.host).as_str())
    {
        return Err(StatusCode::FORBIDDEN);
    }
    if post && let Some(key) = &app.key {
        use subtle::ConstantTimeEq;
        let got = h
            .get("x-workspace-key")
            .map(|v| v.as_bytes())
            .unwrap_or_default();
        if !bool::from(got.ct_eq(key.as_bytes())) {
            return Err(StatusCode::FORBIDDEN);
        }
    }
    Ok(())
}
async fn home(State(app): State<Shared>, h: HeaderMap) -> Result<impl IntoResponse, StatusCode> {
    same_origin(&app, &h, false)?;
    Ok((
        [
            (header::CACHE_CONTROL, "no-store"),
            (header::X_FRAME_OPTIONS, "DENY"),
            (
                header::CONTENT_SECURITY_POLICY,
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; worker-src blob:; connect-src 'self'; img-src data: blob:; frame-ancestors 'none'; base-uri 'none'",
            ),
        ],
        Html(app.html.clone()),
    ))
}
fn acceptable(batch: &Batch, demo: bool) -> bool {
    !batch.changes.is_empty()
        && batch.changes.len() <= 128
        && batch.changes.iter().all(|edit| match edit {
            Edit::Put(Fact::Level { .. } | Fact::Layer { .. })
            | Edit::Remove(Key::Level(_) | Key::Layer(_, _)) => true,
            Edit::Put(Fact::Link {
                id: 12,
                source: 5 | 31,
                kind: Kind::Owner,
                target: 21,
                until: None,
            })
            | Edit::Remove(Key::Link(12)) => demo,
            _ => false,
        })
}
/// Apply the Studio graph menu. Real workspaces must pass a null sample.
pub fn dispatch(k: &mut Kernel, info: &Value, data: Value) -> Outcome<Value> {
    let demo = !info.is_null();
    let time = if demo { 110 } else { now() };
    let c = ctx("editor", "focus", time);
    let reviewer = ctx("reviewer", "focus", time);
    if data == "workspace" {
        let at = k.stamp(&c)?;
        let focus = if demo {
            Some(21)
        } else {
            k.query(
                &c,
                Query::Plane {
                    plane: Plane::Entities,
                    after: None,
                    limit: 1,
                },
            )?
            .nodes
            .first()
            .map(|n| n.id)
        };
        return Ok(json!({"at":at,"info":info,"demo":demo,"focus":focus}));
    }
    if data == "history" {
        let history = if demo {
            k.journal(&ctx("reviewer", "q2", time))?
        } else {
            Journal::default()
        };
        let changes = k.latest_operations(&reviewer, 100)?;
        let decisions = k.decisions(&reviewer, 50)?;
        return Ok(
            json!({"at":k.stamp(&c)?,"history":history,"changes":changes,"decisions":decisions}),
        );
    }
    if let Some(value) = data.get("undo") {
        if data.as_object().is_none_or(|o| o.len() != 1) {
            return Err(Fault::Denied);
        }
        let at: Stamp = serde_json::from_value(value.clone())?;
        if k.stamp(&c)? != at {
            return Err(Fault::Stale);
        }
        let last = k
            .latest_operations(&reviewer, 1)?
            .last()
            .ok_or(Fault::Denied)?
            .revision;
        let batch = k.reversal(&reviewer, last)?;
        if !acceptable(&batch, demo) {
            return Err(Fault::Denied);
        }
        return commit(k, &c, &Batch { at, ..batch });
    }
    let req: Request = serde_json::from_value(data)?;
    let write = match &req {
        Request::Preview(b) | Request::Apply(b) | Request::Simulate { batch: b, .. } => Some(b),
        _ => None,
    };
    if write.is_some_and(|b| !acceptable(b, demo)) {
        return Err(Fault::Denied);
    }
    if let Request::Apply(batch) = req {
        commit(k, &c, &batch)
    } else {
        Ok(serde_json::to_value(k.dispatch(&c, req)?)?)
    }
}

fn commit(k: &mut Kernel, c: &Context<'_>, batch: &Batch) -> Outcome<Value> {
    let at = k.apply(c, batch)?;
    // Review is a separate transaction. Its failure must not invite a second write.
    let reviewed = k.finish_task(&ctx("reviewer", "focus", c.now)).is_ok();
    Ok(json!({"stamp":at,"reviewed":reviewed}))
}

async fn rpc(
    State(app): State<Shared>,
    h: HeaderMap,
    Json(input): Json<Value>,
) -> Result<impl IntoResponse, StatusCode> {
    same_origin(&app, &h, true)?;
    let answer = tokio::task::spawn_blocking(move || (app.handle)(input))
        .await
        .map_err(|_| StatusCode::SERVICE_UNAVAILABLE)??;
    Ok(([(header::CACHE_CONTROL, "no-store")], Json(answer)))
}

pub fn reply(result: Outcome<Value>) -> Value {
    result.unwrap_or_else(|e|json!({"error":match e{
        Fault::Denied=>"denied",Fault::Stale=>"stale",Fault::Confirmation=>"confirmation_required",
        Fault::Invalid(msg)=>msg,Fault::Conflict=>"conflict",Fault::Encoding(_)=>"invalid_request",
        Fault::Storage(_)=>"storage_unavailable"
    }}))
}

pub(super) async fn serve(
    root: &Path,
    k: Kernel,
    info: Value,
    directory: Option<String>,
    port: u16,
) -> Result<(), Box<dyn std::error::Error>> {
    let graph = Mutex::new(k);
    start(
        root,
        port,
        directory.is_some(),
        Box::new(move |input| {
            let mut k = graph.lock().map_err(|_| StatusCode::SERVICE_UNAVAILABLE)?;
            if input == "workspace"
                && let Some(directory) = &directory
                && matches!(k.stamp(&ctx("editor", "focus", now())), Err(Fault::Stale))
            {
                *k = open_workspace(directory).map_err(|_| StatusCode::SERVICE_UNAVAILABLE)?;
            }
            Ok(reply(dispatch(&mut k, &info, input)))
        }),
    )
    .await
}

/// Host requests always require the per-session key and same origin.
/// The host checks its own grants and expiration inside the handler.
pub async fn listen(
    root: &Path,
    port: u16,
    handle: impl Fn(Value) -> Result<Value, StatusCode> + Send + Sync + 'static,
) -> Result<(), Box<dyn std::error::Error>> {
    start(root, port, true, Box::new(handle)).await
}

async fn start(
    root: &Path,
    port: u16,
    private: bool,
    handle: Box<Handler>,
) -> Result<(), Box<dyn std::error::Error>> {
    let html = std::fs::read_to_string(root.join("ui/concept-dist/cognition.html"))
        .map_err(|_| "Build the local page with node ui/cognition/build.mjs first")?;
    let socket = tokio::net::TcpListener::bind(("127.0.0.1", port)).await?;
    let host = socket.local_addr()?.to_string();
    let key = if private {
        use ring::rand::{SecureRandom, SystemRandom};
        let mut bytes = [0u8; 16];
        SystemRandom::new()
            .fill(&mut bytes)
            .map_err(|_| "workspace key unavailable")?;
        Some(format!("{:032x}", u128::from_be_bytes(bytes)))
    } else {
        None
    };
    println!(
        "http://{host}/{}",
        key.as_ref()
            .map(|key| format!("#{key}"))
            .unwrap_or_default()
    );
    let app = Arc::new(App {
        handle,
        host,
        key,
        html,
    });
    axum::serve(
        socket,
        Router::new()
            .route("/", get(home))
            .route("/rpc", post(rpc))
            .layer(DefaultBodyLimit::max(131072))
            .with_state(app),
    )
    .with_graceful_shutdown(async {
        let _ = tokio::signal::ctrl_c().await;
    })
    .await?;
    Ok(())
}
