"""One single-project maximum-size menu, crossing a graph page and similar copy names."""
import argparse
import tempfile
import time
import os
from pathlib import Path

from agent_trial import conversation, local
from exercise import count
from fixtures import ARTIFACTS, LOCAL, batch, by_actor, connect, git, register, save


def run(root, folder):
    copies = []
    expected = {}
    for index in range(1, 33):
        repo = root / str(index)
        repo.mkdir()
        git(repo, "init", "-q", "-b", "trunk")
        git(repo, "commit", "-q", "--allow-empty", "-m", str(index))
        name = "镜像 " + str(index)
        copies.append({"name":name, "path":str(repo), "release":index == 23})
        expected[name] = git(repo, "rev-parse", "HEAD")
    register(root, copies, project="印厂工具", host="南区主机", dependency="样张库", relay="转发机", relay_builds=False)
    for name, scope, question in [
            ("all", "view", "从「南区主机」沿登记的承载关系反查，它有哪些代码副本，属于哪个项目？不要读取版本。"),
            ("named", "copy-132", "只读印厂工具的「镜像 32」的 Git 版本，别换成其他副本。给我副本名、分支、完整提交号和请求编号。"),
            ("different", "copy-103", "只读印厂工具的「镜像 32」的 Git 版本，别换成其他副本。"),
            ("role", "release", "按登记，印厂工具是否依赖样张库？请核对路径，只读当前发布副本的版本。")]:
        initial = count(root)
        start = time.monotonic()
        with connect(root,name,scope) as c:
            row = conversation(c,question,LOCAL,local,"cards")
        row.update(name=name, data="synthetic", scope=scope, expected=expected,
                   tasks=by_actor(root,name), elapsed_ms=round((time.monotonic()-start)*1000),
                   actual=count(root)-initial)
        save(folder/(name+".json"),row)
        print(name,row["status"],[step["tool"] for step in c.trace],row["actual"],flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    args = parser.parse_args()
    os.umask(0o077)
    ARTIFACTS.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ARTIFACTS) as tmp:
        run(Path(tmp).resolve(),batch(args.tag))
