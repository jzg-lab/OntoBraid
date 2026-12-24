//! Small, typed scenarios against the public API. The caller specifies a fixture and ordered operations.
use super::*;

fn bind(value: &mut Value, stamp: &Value, cursor: &Value) {
    match value {
        Value::Array(values) => values.iter_mut().for_each(|v| bind(v, stamp, cursor)),
        Value::Object(map) => map.values_mut().for_each(|v| bind(v, stamp, cursor)),
        Value::String(s) if s == "$stamp" => *value = stamp.clone(),
        Value::String(s) if s == "$cursor" => *value = cursor.clone(),
        _ => (),
    }
}

fn action(k: &mut Kernel, ctx: &Context<'_>, request: &Value) -> Outcome<Value> {
    let at = k.stamp(ctx)?;
    if let Some(q) = request.get("query") {
        return Ok(json!(k.query(ctx, serde_json::from_value(q.clone())?)?));
    }
    if let Some(data) = request.get("put") {
        let changes: Vec<Fact> = serde_json::from_value(data.clone())?;
        let batch = Batch {
            at,
            evidence: "synthetic change".into(),
            changes: changes.into_iter().map(Edit::Put).collect(),
        };
        return if request["preview"] == true {
            Ok(json!(k.preview(ctx, &batch)?))
        } else {
            Ok(json!({"applied": k.apply(ctx, &batch)?.revision}))
        };
    }
    if let Some(data) = request.get("centers") {
        let q = PatternRequest {
            at,
            centers: serde_json::from_value(data.clone())?,
            budget: serde_json::from_value(request["budget"].clone())?,
        };
        return Ok(json!(if let Some(edge) = request["omit"].as_u64() {
            k.patterns_without(ctx, &q, edge as Id)?
        } else {
            k.patterns(ctx, &q)?
        }));
    }
    Err(Fault::Invalid("experiment action"))
}

pub fn exercise(k: &mut Kernel, config: &Value, path: &std::path::Path) -> Result<Value> {
    let facts: Vec<Fact> = serde_json::from_value(config["facts"].clone())?;
    apply(k, "seed", facts.into_iter().map(Edit::Put).collect())?;
    let mut trace = vec![];
    let mut cursor = Value::Null;
    let original = k.stamp(&editor("inspect"))?;
    if let Some(node) = config["coverage"].as_u64() {
        k.attest_coverage(node as Id, original.revision, 100, 150, "本机模拟核对")?;
    }
    for step in config["steps"].as_array().ok_or("steps")? {
        let ctx = Context {
            task: step["task"].as_str().unwrap_or("exercise"),
            now: step["time"].as_i64().unwrap_or(100),
            subject: if step["viewer"] == true {
                "viewer"
            } else {
                "editor"
            },
        };
        let stamp = if step["old"] == true {
            original.clone()
        } else {
            k.stamp(&ctx)?
        };
        let mut query = step.clone();
        bind(&mut query, &json!(stamp), &cursor);
        let start = Instant::now();
        let reply = if step["reopen"] == true {
            k.checkpoint()?;
            *k = Kernel::open(path)?;
            json!({"reopened":true,"mapped":k.mapping_limit().is_some()})
        } else {
            match action(k, &ctx, &query) {
                Ok(data) => data,
                Err(Fault::Denied) => json!({"error":"denied"}),
                Err(Fault::Stale) => json!({"error":"stale"}),
                Err(Fault::Conflict) => json!({"error":"conflict"}),
                Err(Fault::Confirmation) => json!({"error":"confirmation"}),
                Err(Fault::Invalid(_)) => json!({"error":"invalid"}),
                Err(e) => return Err(e.into()),
            }
        };
        if !reply["cursor"].is_null() {
            cursor = reply["cursor"].clone();
        }
        trace.push(json!({"query":query,"value":reply,"us":start.elapsed().as_micros()}));
    }
    Ok(
        json!({"trace":trace,"initial":original.revision,"revision":k.stamp(&editor("inspect"))?.revision,
              "journal":k.journal(&editor("exercise"))?}),
    )
}
