"""Populate a new disposable work root. No keys, devices or user project data."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1
import json
import os
from pathlib import Path
import shutil
import sys
import time
from urllib.request import urlopen

from audit import HERE, PLAN, check, p

TREE = "bc8cc47f43a930111713d4c0c4ba982d7c5a1897f8ee80d38d81f408de8d0723"
REMOTE = "pgasawa/continual-learning-bench"


def sources(tree):
    files = {
        x["path"]: x["sha"]
        for x in tree
        if x["type"] == "blob"
        and (
            x["path"].startswith(("src/", "configs/", "data/database_exploration/"))
            or x["path"]
            in [".python-version", "pyproject.toml", "README.md", "LICENSE", "uv.lock"]
        )
    }
    check(p.fingerprint(files) == TREE, "upstream tree mismatch")
    return files


def download(url, target, expected):
    def valid(path):
        if len(expected) == 64:
            return p.sha(path) == expected
        data = path.read_bytes()
        return (
            sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            == expected
        )

    if target.exists():
        check(valid(target), "invalid cached file")
        return
    target.parent.mkdir(exist_ok=True, parents=True)
    part = target.with_name(target.name + ".part")
    for i in range(4):
        try:
            with urlopen(url, timeout=90) as response, part.open("wb") as f:
                shutil.copyfileobj(response, f, 1024 * 1024)
            check(valid(part), "download mismatch")
            part.replace(target)
            return
        except OSError:
            if i == 3:
                raise RuntimeError(f"download failed for {target.name}") from None
            time.sleep(i + 1)


def prepare(w):
    os.umask(0o077)
    w = w.resolve()
    check(
        w.is_dir() and not any(w.iterdir()) and w.stat().st_mode & 0o077 == 0,
        "use a new private directory",
    )
    for name in ["home", "tmp", "engine/examples", "deploy/bootstrap"]:
        (w / name).mkdir(parents=True)
    ref = PLAN["commit"]
    with urlopen(
        f"https://api.github.com/repos/{REMOTE}/git/trees/{ref}?recursive=1", timeout=40
    ) as response:
        files = sources(json.load(response)["tree"])
    jobs = [
        (
            f"https://raw.githubusercontent.com/{REMOTE}/{ref}/{name}",
            w / "meta" / name,
            digest,
        )
        for name, digest in files.items()
    ]
    with ThreadPoolExecutor(10) as pool:
        list(pool.map(lambda a: download(*a), jobs))
    previous = p.read(HERE / PLAN["inputs"])
    for name, digest in previous["files"].items():
        if name.startswith("meta/"):
            check(p.sha(w / name) == digest, "benchmark changed")
            continue
        download(previous["db"] + "/resolve/main/" + name, w / name, digest)
        os.link(w / name, w / "meta/data/database_exploration" / name)
    embed = PLAN["embedding"]
    for name in ["tokenizer.json", "onnx/model.onnx"]:
        dest = w / Path(name).name
        download(
            f"https://huggingface.co/{embed['repo']}/resolve/{embed['revision']}/{name}",
            dest,
            embed[dest.name],
        )
    repo = HERE.parents[3]
    for f in ["Cargo.lock", "Cargo.toml"]:
        shutil.copyfile(repo / "node-rs" / f, w / "engine" / f)
    shutil.copytree(repo / "node-rs/src", w / "engine/src")
    for f in ("mesh", "node"):
        file = Path("deploy/bootstrap") / f"clusterpilot-member-{f}.service"
        shutil.copyfile(repo / file, w / file)
    shutil.copyfile(HERE / "graph.rs", w / "engine/examples/graph.rs")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
