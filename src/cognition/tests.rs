use super::Change::{AddNode, Connect, Disconnect};
use super::Direction::{Incoming, Outgoing};
use super::{Change, Neighbor, Reach, Store};

fn link(relation: u32, source: u32, kind: u32, target: u32) -> Change {
    Connect {
        relation,
        source,
        kind,
        target,
    }
}

#[test]
fn website_and_host_find_the_same_copies_without_counting_a_relay() {
    let (site, copy_a, copy_b, host, relay, independent) = (1, 10, 11, 21, 22, 23);
    let (has_copy, runs_on, routes_via) = (1, 2, 3);
    let mut store = Store::open(":memory:").unwrap();
    store
        .apply(
            0,
            &[
                AddNode(site),
                AddNode(host),
                AddNode(copy_b),
                AddNode(copy_a),
                AddNode(relay),
                AddNode(independent),
                link(1, site, has_copy, copy_b),
                link(2, site, has_copy, copy_a),
                link(3, copy_a, runs_on, host),
                link(4, copy_b, runs_on, host),
                link(5, site, routes_via, relay),
            ],
        )
        .unwrap();
    let graph = store.graph();
    let ids = |node, direction, kind| {
        graph
            .neighbors(node, direction, Some(kind))
            .unwrap()
            .unwrap()
            .iter()
            .map(|n| n.node)
            .collect::<Vec<_>>()
    };
    assert_eq!(ids(site, Outgoing, has_copy), [copy_a, copy_b]);
    assert_eq!(ids(host, Incoming, runs_on), [copy_a, copy_b]);
    assert!(ids(relay, Incoming, runs_on).is_empty());
    assert_eq!(ids(relay, Incoming, routes_via), [site]);
    assert_eq!(
        graph.neighbors(independent, Outgoing, None).unwrap(),
        Some(std::borrow::Cow::Borrowed([].as_slice()))
    );
    assert_eq!(
        graph.reachable(independent, Incoming, None, 0).unwrap(),
        Some(Reach {
            nodes: vec![independent],
            scanned: 0,
            truncated: false
        })
    );
    assert_eq!(graph.neighbors(404, Incoming, None).unwrap(), None);
    assert_eq!(graph.reachable(404, Outgoing, None, 0).unwrap(), None);
}

#[test]
fn filtered_lookup_skips_unrelated_kinds_in_both_directions() {
    let mut store = Store::open(":memory:").unwrap();
    let mut changes = vec![
        AddNode(0),
        AddNode(u32::MAX),
        link(u32::MAX, 0, 2, u32::MAX),
    ];
    for id in 1..=10_000 {
        changes.push(AddNode(id));
        let kind = if id % 2 == 0 { 1 } else { u32::MAX };
        changes.push(link(id, 0, kind, id));
        changes.push(link(id + 10_000, id, kind, u32::MAX));
    }
    store.apply(0, &changes).unwrap();
    let graph = store.graph();
    for (start, direction, end) in [(0, Outgoing, u32::MAX), (u32::MAX, Incoming, 0)] {
        assert_eq!(
            graph
                .neighbors(start, direction, None)
                .unwrap()
                .unwrap()
                .len(),
            10_001
        );
        assert_eq!(
            graph
                .neighbors(start, direction, Some(2))
                .unwrap()
                .unwrap()
                .as_ref(),
            &[Neighbor {
                kind: 2,
                node: end,
                relation: u32::MAX
            }]
        );
        assert_eq!(
            graph
                .reachable(start, direction, Some(2), 1)
                .unwrap()
                .unwrap(),
            Reach {
                nodes: vec![start, end],
                scanned: 1,
                truncated: false
            }
        );
    }
}

#[test]
fn cycles_parallel_edges_and_diamonds_charge_each_entry_once() {
    let mut store = Store::open(":memory:").unwrap();
    store
        .apply(
            0,
            &[
                AddNode(1),
                AddNode(2),
                AddNode(3),
                AddNode(4),
                link(1, 1, 1, 1),
                link(3, 1, 1, 2),
                link(2, 1, 1, 2),
                link(4, 1, 1, 3),
                link(5, 2, 1, 4),
                link(6, 3, 1, 4),
                link(7, 4, 1, 1),
            ],
        )
        .unwrap();
    let graph = store.graph();
    let reach = |budget| graph.reachable(1, Outgoing, None, budget).unwrap().unwrap();
    assert_eq!(
        reach(0),
        Reach {
            nodes: vec![1],
            scanned: 0,
            truncated: true
        }
    );
    assert_eq!(
        reach(3),
        Reach {
            nodes: vec![1, 2],
            scanned: 3,
            truncated: true
        }
    );
    assert_eq!(
        reach(6),
        Reach {
            nodes: vec![1, 2, 3, 4],
            scanned: 6,
            truncated: true
        }
    );
    assert_eq!(
        reach(7),
        Reach {
            nodes: vec![1, 2, 3, 4],
            scanned: 7,
            truncated: false
        }
    );
    assert_eq!(reach(7), reach(usize::MAX));
    assert_eq!(
        graph
            .reachable(1, Incoming, Some(1), 7)
            .unwrap()
            .unwrap()
            .nodes,
        [1, 4, 2, 3]
    );
}

#[test]
fn long_chain_can_stop_at_a_budget_or_reach_the_end() {
    let mut store = Store::open(":memory:").unwrap();
    let mut changes = vec![AddNode(0)];
    for id in 1..=10_000 {
        changes.push(AddNode(id));
        changes.push(link(id, id - 1, 1, id));
    }
    store.apply(0, &changes).unwrap();
    let graph = store.graph();
    let partial = graph.reachable(0, Outgoing, Some(1), 512).unwrap().unwrap();
    assert!(partial.truncated);
    assert_eq!(partial.nodes.last(), Some(&512));
    let full = graph
        .reachable(10_000, Incoming, None, 10_000)
        .unwrap()
        .unwrap();
    assert!(!full.truncated);
    assert_eq!(full.scanned, 10_000);
    assert!(full.nodes.into_iter().eq((0..=10_000).rev()));
}

#[test]
fn replacing_a_relation_survives_reopen_in_both_directions() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("graph.sqlite");
    let mut store = Store::open(&path).unwrap();
    store
        .apply(0, &[AddNode(21), AddNode(1), AddNode(2), link(1, 21, 7, 1)])
        .unwrap();
    store.apply(1, &[Disconnect(1), link(2, 21, 7, 2)]).unwrap();
    let check = |store: &Store| {
        let graph = store.graph();
        assert_eq!(graph.revision(), 2);
        assert_eq!(
            graph
                .neighbors(21, Outgoing, None)
                .unwrap()
                .unwrap()
                .as_ref(),
            &[Neighbor {
                kind: 7,
                node: 2,
                relation: 2
            }]
        );
        assert!(
            graph
                .neighbors(1, Incoming, None)
                .unwrap()
                .unwrap()
                .is_empty()
        );
        assert_eq!(
            graph
                .reachable(2, Incoming, Some(7), 1)
                .unwrap()
                .unwrap()
                .nodes,
            [2, 21]
        );
    };
    check(&store);
    drop(store);
    check(&Store::open(path).unwrap());
}

#[test]
fn failed_batch_preserves_published_and_persisted_revision() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("graph.sqlite");
    let mut store = Store::open(&path).unwrap();
    store
        .apply(0, &[AddNode(1), AddNode(2), link(1, 1, 1, 2)])
        .unwrap();
    let err = store
        .apply(1, &[Disconnect(1), AddNode(3), link(2, 3, 1, 404)])
        .unwrap_err();
    assert_eq!(
        err.sqlite_error_code(),
        Some(rusqlite::ErrorCode::ConstraintViolation)
    );
    assert!(store.apply(1, &[AddNode(3), Disconnect(404)]).is_err());
    for snapshot in [&store, &Store::open(&path).unwrap()] {
        let graph = snapshot.graph();
        assert_eq!(graph.revision(), 1);
        assert_eq!(graph.neighbors(3, Incoming, None).unwrap(), None);
        assert_eq!(
            graph
                .reachable(1, Outgoing, None, 1)
                .unwrap()
                .unwrap()
                .nodes,
            [1, 2]
        );
    }
}

#[test]
fn stale_writers_cannot_overwrite_a_newer_revision() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("graph.sqlite");
    let mut first = Store::open(&path).unwrap();
    let mut stale = Store::open(&path).unwrap();
    first.apply(0, &[AddNode(21)]).unwrap();
    assert!(first.apply(0, &[AddNode(22)]).is_err());
    assert!(stale.apply(0, &[AddNode(22)]).is_err());
    assert!(stale.apply(1, &[AddNode(22)]).is_err());
    assert_eq!(stale.graph().revision(), 0);
    let reopened = Store::open(path).unwrap();
    assert_eq!(reopened.graph().revision(), 1);
    assert!(
        reopened
            .graph()
            .neighbors(21, Outgoing, None)
            .unwrap()
            .is_some()
    );
    assert!(
        reopened
            .graph()
            .neighbors(22, Outgoing, None)
            .unwrap()
            .is_none()
    );
}

#[test]
fn packed_pages_and_overlays_match_after_restart_and_compaction() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("cache.sqlite");
    let mut store = Store::open(&path).unwrap();
    let mut changes = vec![AddNode(0)];
    for id in 1..=2050 {
        changes.push(AddNode(id));
        changes.push(link(id, 0, id % 3, id));
    }
    store.apply(0, &changes).unwrap();
    let original = store.graph().clone();
    store.checkpoint().unwrap();
    let pinned = store.graph().clone();
    assert!(pinned.mapping_limit().is_some_and(|x| x > 0));
    let compare = |left: &super::Graph, right: &super::Graph| {
        for kind in [None, Some(0), Some(1), Some(2), Some(3)] {
            for (root, dir) in [
                (0, Outgoing),
                (1, Incoming),
                (2048, Incoming),
                (2051, Incoming),
            ] {
                assert_eq!(
                    left.neighbors(root, dir, kind).unwrap(),
                    right.neighbors(root, dir, kind).unwrap()
                );
                for budget in [0, 1, 255, 256, 257, 700, 3000] {
                    assert_eq!(
                        left.reachable(root, dir, kind, budget).unwrap(),
                        right.reachable(root, dir, kind, budget).unwrap()
                    );
                }
            }
        }
    };
    compare(&original, &pinned);
    store
        .apply(1, &[Disconnect(1), AddNode(2051), link(3000, 0, 2, 2051)])
        .unwrap();
    assert_eq!(store.graph().overlay_rows(), 4);
    let reloaded = Store::open_mapped(&path).unwrap();
    assert_eq!(reloaded.graph().overlay_rows(), 4);
    let fresh = Store::open(&path).unwrap();
    compare(store.graph(), fresh.graph());
    compare(reloaded.graph(), fresh.graph());
    store.checkpoint().unwrap();
    assert_eq!(store.graph().overlay_rows(), 0);
    compare(store.graph(), fresh.graph());
    compare(&pinned, &original);
    compare(reloaded.graph(), fresh.graph());
}

#[test]
fn broken_snapshot_recovers_from_the_authority() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("cache.sqlite");
    let mut store = Store::open(&path).unwrap();
    store
        .apply(0, &[AddNode(4), AddNode(2), link(1, 4, 1, 2)])
        .unwrap();
    store.checkpoint().unwrap();
    drop(store);
    let file = std::fs::read_dir(dir.path())
        .unwrap()
        .flatten()
        .find(|e| e.path().extension().is_some_and(|x| x == "csr"))
        .unwrap()
        .path();
    std::fs::write(file, b"broken").unwrap();
    let mut store = Store::open_mapped(&path).unwrap();
    assert!(store.graph().mapping_limit().is_none());
    assert_eq!(
        store
            .graph()
            .reachable(4, Outgoing, None, 1)
            .unwrap()
            .unwrap()
            .nodes,
        [4, 2]
    );
    store.checkpoint().unwrap();
    assert!(store.graph().mapping_limit().is_some());
}
