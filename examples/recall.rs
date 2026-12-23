//! Offline retrieval probe. Only document lengths, term occurrences and query
//! concepts cross this interface. No answers, evidence labels or model tools.
use oh_my_brain::cognition::{Change, Direction, Store};
use serde::Deserialize;
use std::io::{self, BufRead, Write};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Input {
    lengths: Vec<u32>,
    // Each row is the posting list of one concept (positions start at 0).
    terms: Vec<Vec<(u32, u32)>>,
    queries: Vec<Vec<usize>>,
    k: usize,
}

fn retrieve(data: Input) -> Result<Vec<[Vec<usize>; 2]>, Box<dyn std::error::Error>> {
    let n = data.lengths.len();
    if n == 0 || n > 200_000 || data.terms.len() > 300_000 || data.k == 0 {
        return Err("invalid size".into());
    }
    let mut store = Store::open(":memory:")?;
    let mut changes: Vec<_> = (1..=(n + data.terms.len()) as u32)
        .map(Change::AddNode)
        .collect();
    let mut counts = vec![0.0];
    let entry = |t: usize| (n + t + 1) as u32;
    for (t, row) in data.terms.iter().enumerate() {
        for &(i, count) in row {
            if i as usize >= n || count == 0 {
                return Err("bad occurrence".into());
            }
            changes.push(Change::Connect {
                source: i + 1,
                target: entry(t),
                kind: 2,
                relation: counts.len().try_into()?,
            });
            counts.push(count as f64);
        }
    }
    store.apply(0, &changes)?;
    let avg = (data.lengths.iter().map(|v| *v as f64).sum::<f64>() / n as f64).max(1.0);
    let mut answers = Vec::new();
    for query in data.queries {
        let mut hits = vec![0.0; n];
        let mut scores = vec![0.0; n];
        for t in query {
            if t >= data.terms.len() {
                return Err("unknown concept".into());
            }
            let row = store
                .graph()
                .neighbors(entry(t), Direction::Incoming, Some(2))?
                .ok_or("bad root")?;
            let weight = ((n as f64 + 1.0) / (row.len() as f64 + 0.5)).ln();
            for edge in row.iter() {
                let i = (edge.node - 1) as usize;
                let tf = counts[edge.relation as usize];
                hits[i] += 1.0;
                scores[i] +=
                    weight * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * data.lengths[i] as f64 / avg));
            }
        }
        let rank = |v: &[f64]| {
            let mut ids: Vec<_> = (0..n).filter(|&i| v[i] > 0.0).collect();
            ids.sort_unstable_by(|&a, &b| v[b].total_cmp(&v[a]).then(b.cmp(&a)));
            ids.truncate(data.k);
            ids
        };
        answers.push([rank(&hits), rank(&scores)]);
    }
    Ok(answers)
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut stdout = io::stdout().lock();
    for line in io::stdin().lock().lines() {
        let response = retrieve(serde_json::from_str(&line?)?)?;
        serde_json::to_writer(&mut stdout, &response)?;
        writeln!(stdout)?;
        stdout.flush()?;
    }
    Ok(())
}
