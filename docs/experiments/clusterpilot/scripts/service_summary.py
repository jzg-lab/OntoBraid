"""One bounded read inside a disposable lab VM. Only print the agreed summary.

The caller selects a local, purpose-created VM and supplies trusted mappings
from the lab deployment records. No container list or unit details are exported.
"""
import json
import re
import subprocess
import sys
import time
from collections import defaultdict

NAME = re.compile(r"[A-Za-z0-9@._:-]{1,96}")
UNIT = re.compile(r"(?:[A-Za-z0-9@._:-]|\\x[0-9a-fA-F]{2})+\.service")
LIMIT = 512


def read(command):
    result = subprocess.run(command, check=True, capture_output=True, timeout=4,
                            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    if len(result.stdout) > 1024 * 1024:
        raise ValueError("source too large")
    return result.stdout.decode()


def units(registered):
    rows = json.loads(read(["/usr/bin/systemctl", "list-units", "--all", "--type=service",
                            "--output=json", "--no-pager"]))
    seen = set()
    for row in rows:
        name = row["unit"]
        if row["load"] != "loaded":
            continue
        if not UNIT.fullmatch(name) or len(name) > 96 or name in seen:
            raise ValueError("unsupported service identity")
        seen.add(name)
        active, sub = row["active"], row["sub"]
        running = active == "active" and sub == "running"
        state = "running" if running else "exited" if sub == "exited" else (
            active if active in {"failed", "inactive"} else "other")
        yield dict(source="systemd", scope="system", role=name, identity=registered.get(name),
                   instances=1, running=int(running), state=state)


def compose(registered):
    template = ('[{{json .ID}},{{json (.Label "com.docker.compose.project")}},'
                '{{json (.Label "com.docker.compose.service")}},{{json .State}}]')
    output = read(["/usr/bin/docker", "--host", "unix:///var/run/docker.sock",
                   "container", "ls", "--all", "--no-trunc", "--filter",
                   "label=com.docker.compose.project", "--format", template])
    groups = defaultdict(list)
    seen = set()
    for line in output.splitlines():
        cid, scope, role, state = json.loads(line)
        if not re.fullmatch("[a-f0-9]{64}", cid) or cid in seen:
            raise ValueError("invalid instance")
        if not NAME.fullmatch(scope) or not NAME.fullmatch(role):
            raise ValueError("ambiguous deployment")
        seen.add(cid)
        match = registered.get(cid, {})
        identity = match.get("deployment") if (match.get("scope"), match.get("role")) == (scope, role) else None
        groups[scope, role].append((identity, state))
    for (scope, role), copies in sorted(groups.items()):
        # If even one instance does not match the operator's independent
        # registration, the whole observation is only a hint.
        identities = {item[0] for item in copies}
        identity = next(iter(identities)) if len(identities) == 1 else None
        running = sum(s == "running" for _, s in copies)
        state = "running" if running else "exited" if all(s == "exited" for _, s in copies) else "other"
        yield dict(source="compose", scope=scope, role=role, identity=identity,
                   instances=len(copies), running=running, state=state)


def collect(grant):
    if not (int(time.time()) < grant["until"] and grant["sources"] == ["compose", "systemd"]):
        raise ValueError("expired or unsupported scope")
    items, coverage = [], []
    for key, get in [("compose", lambda: compose(grant["registered"])),
                     ("systemd", lambda: units(grant.get("registered_units", {})))]:
        try:
            rows = list(get())
            if len(rows) + len(items) > LIMIT:
                raise ValueError("scope exceeds lab limit")
            coverage.append(dict(source=key, ok=True, count=len(rows)))
            items.extend(rows)
        except (ValueError, OSError, subprocess.SubprocessError, TypeError, KeyError):
            coverage.append(dict(source=key, ok=False, count=0))
    observed = int(time.time())
    if observed >= grant["until"]:
        raise ValueError("expired")
    return dict(profile=grant["source"], observed=observed, items=items, coverage=coverage)


if __name__ == "__main__":
    grant = globals().get("GRANT") or json.load(sys.stdin)
    print(json.dumps(collect(grant)))
