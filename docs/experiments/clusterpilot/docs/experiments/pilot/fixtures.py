"""Private local workspaces, short-lived grants and portable, redacted run records."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from client import Client, HERE, ROOT, command

ARTIFACTS = ROOT / "artifacts/resource-pilot"
LOCAL = "qwen2.5-1.5b-local"


def batch(tag):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,48}", tag):
        raise ValueError("Choose a new short batch name")
    folder = HERE / "runs" / tag
    folder.mkdir(parents=True)
    return folder


def portable(data):
    if isinstance(data, dict):
        return {k: portable(v) for k, v in data.items()
                if k not in ("workspace", "digest", "key_file", "path")}
    if isinstance(data, list):
        return [portable(v) for v in data]
    if isinstance(data, str):
        if re.search(r"(/Users/|/private/|/var/folders|[Bb]earer |sk-[a-zA-Z0-9]{8}|x-workspace-key|/#[a-f0-9]{32})", data):
            raise ValueError("Unexpected sensitive field")
        return re.sub(r"^agent-page-[a-f0-9]{32}$", "agent-page-owner", data)
    return data


def save(file, data):
    raw = json.dumps(portable(data), ensure_ascii=False, indent=2, allow_nan=False)
    with file.open("x", encoding="utf8") as stream:
        stream.write(raw + "\n")


def git(path, *args):
    # Fixtures are disposable. Do not fetch, run hooks, sign or load user Git configuration.
    env = {"PATH": os.environ["PATH"], "HOME": str(path), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_ALLOW_PROTOCOL": "file",
           "GIT_AUTHOR_DATE": "2026-12-01T12:00:00+00:00",
           "GIT_COMMITTER_DATE": "2026-12-01T12:00:00+00:00"}
    return subprocess.check_output(["git", "-c", "core.hooksPath=" + os.devnull,
                                    "-c", "user.name=Pilot", "-c", "user.email=pilot@example.invalid",
                                    "-C", path, *args], env=env, text=True, timeout=30).strip()


def synthetic(root):
    copies = []
    for side, name in (("a", "灯塔"), ("b", "远帆")):
        path = root / side
        path.mkdir()
        git(path, "init", "-q", "-b", "main")
        git(path, "commit", "-q", "--allow-empty", "-m", "fixture " + side)
        copies.append({"path": str(path), "name": name, "release": side == "b"})
    register(root, copies, project="海风画册", dependency="素材库",
             host="青岛机房", relay="白鹭中继", relay_builds=False)


def register(root, copies, **fields):
    path = root / "registration.json"
    path.write_text(json.dumps(dict(fields, copies=copies), ensure_ascii=False))
    return command("init", root / "workspace", path)


def add_copy(root, name):
    third = root / "c"
    git(root, "clone", "--quiet", "--local", "--no-hardlinks", "--", root / "a", third)
    reg = root / "additional.json"
    reg.write_text(json.dumps({"name": name, "path": str(third)}, ensure_ascii=False))
    return command("add", root / "workspace", reg)


@contextmanager
def isolated(real=True):
    os.umask(0o077)
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="exercise-", dir=ARTIFACTS) as tmp:
        root = Path(tmp).resolve() / "sample"
        if real:
            subprocess.run(["bash", ROOT / "scripts/resource_pilot.sh", "init", root],
                           cwd=ROOT, check=True, timeout=300)
        else:
            root.mkdir()
            synthetic(root)
        yield root


def grant(root, label, scope, ttl=600):
    path = root / (label + ".grant")
    command("grant", root / "workspace", label, scope, ttl, path)
    assert path.stat().st_mode & 0o777 == 0o600
    return path


def connect(root, label, scope, ttl=600):
    return Client(root / "workspace", grant(root, label, scope, ttl))


def log(root, task):
    return command("log", root / "workspace", task)


def by_actor(root, label):
    rows = command("list", root / "workspace")["tasks"]
    return [log(root, r["task"]) for r in rows if r["actor"] == "agent-" + label]


def ref(response, name):
    matches = [o["ref"] for o in response["objects"] if o["name"] == name]
    assert len(matches) == 1
    return matches[0]
