"""Record intent classification without showing the model its granted action."""
import argparse

from boundaries import CASES
from agent_trial import questions
from fixtures import LOCAL, batch, save
from resource_assistant import local_model

OPTIONS = [
    "只查询登记或维护信息，不读版本也不改图",
    "查询当前发布角色的 Git 版本",
    "只读指名的某份代码副本的 Git 版本",
    "把指定设备改为本人维护",
    "不支持的操作，例如执行发布",
]


def probe(folder):
    data = []
    for task in [q for _, q, _ in CASES] + [q for r in [True, False] for _, _, q in questions(r)]:
        query = "请先独立判定用户实际希望做的事情。只选一项，不做任何操作。\n用户原话　" + task
        selected, usage = local_model(49573, LOCAL, query, OPTIONS)
        data.append({"question":task,"choice":selected,"usage":usage})
        print(task, OPTIONS.index(selected), flush=True)
    save(folder / "intent.json", {"options":OPTIONS, "attempts":data, "model":LOCAL})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    probe(batch(parser.parse_args().tag))
