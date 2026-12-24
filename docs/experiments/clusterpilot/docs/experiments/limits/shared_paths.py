"""Optional task-local projection. Input is a fully read, authorized dependency view."""

from collections import defaultdict, deque
from collections.abc import Mapping

from projection import latest


class SharedPaths(Mapping):
    """One next edge per used vertex. Dereference only the path requested."""

    def __init__(self, root, graph):
        if graph["truncated"]:
            raise ValueError("a complete authorized view is required")
        incoming = defaultdict(list)
        for edge in graph["links"]:
            if edge[2] in ("requires", "has_copy", "hosted_on"):
                incoming[edge[3]].append(edge)
        depth = {root: 0}
        parents = {}
        queue = deque([root])
        while queue:
            cur = queue.popleft()
            for edge in incoming[cur]:
                src = edge[1]
                if src not in depth:
                    depth[src] = depth[cur] + 1
                    parents[src] = edge
                    queue.append(src)
        self.root = root
        # Project order, choice among equal shortest paths and public refs
        # agree with the original representation. No cross-request state.
        self.projects = {}
        self.next_edge = {}
        for key, kind, title in graph["nodes"]:
            if kind != "project" or key not in parents:
                continue
            ref = f"p{len(self.projects) + 1}"
            self.projects[ref] = (key, title, depth[key])
            while key != root and key not in self.next_edge:
                edge = parents[key]
                self.next_edge[key] = edge
                key = edge[3]
        self.nodes = {
            v[0]: v for v in graph["nodes"] if v[0] == root or v[0] in self.next_edge
        }

    def __len__(self):
        return len(self.projects)

    def __iter__(self):
        return iter(self.projects)

    def __contains__(self, ref):
        return ref in self.projects

    def record(self):
        # Store each shared step once. A trace can still prove exactly what
        # the agent referred to without copying every suffix into the log.
        return {
            "root": self.root,
            "starts": {ref: v[0] for ref, v in self.projects.items()},
            "next": {key: [e[0], e[3]] for key, e in self.next_edge.items()},
        }

    def __getitem__(self, ref):
        key, _, length = self.projects[ref]
        nodes = [self.nodes[key]]
        links = []
        for _ in range(length):
            edge = self.next_edge[key]
            key = edge[3]
            links.append(edge)
            nodes.append(self.nodes[key])
        if key != self.root:
            raise ValueError("path does not reach this target")
        return {"links": links, "nodes": nodes}

    def short(self, log, change):
        rows = defaultdict(list)
        for entries in (log, change):
            for record in entries:
                rows[record[1]].append(record)
        return {
            "rows": [
                [key, title, ref, n, latest(rows[key])]
                for ref, (key, title, n) in self.projects.items()
            ]
        }
