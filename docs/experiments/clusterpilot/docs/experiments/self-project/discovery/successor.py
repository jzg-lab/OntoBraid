"""One local model choosing among fresh evidence cards. No remote API."""
from service_check import ROOT, run, Workspace, ServiceReader
from resource_assistant import local_model
from resource_pilot_local import wait_until_ready, RUNTIME
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time


def measure(port, model, lab):
    reader = ServiceReader(lab)
    evidence = reader.call({"op": "list", "source": "compose"})["services"]
    cards = {}
    for item in evidence:
        assigned = "、".join(p["name"] for p in item["projects"]) or "项目未确认"
        card = f'{item["scope"]} / {item["role"]} · {item["instances"]} 个实例 · {assigned}'
        cards[card] = item["id"]
    results = []
    for index, (question, target) in enumerate([
        ("studio-1 这套部署的 web 给哪个项目用？", ("studio-1", "web")),
        ("studio-2 里面的 web 对应哪个项目？", ("studio-2", "web")),
        ("studio-1 的 worker 给哪个项目用？", ("studio-1", "worker")),
        ("studio-3 的 web 现在归哪个项目？", ("studio-3", "web")),
    ]):
        # Both arguments are explicitly specified in the question. This
        # measures a UI binding, not a model guessing an ambiguous referent.
        local = reader.call(dict(op="list", source="compose", scope=target[0], role=target[1]))
        ids = [r["id"] for r in local["services"]]
        for variant in ["all", "filtered", "with_status"]:
            for reverse in [False, True]:
                # The binding contains no selected project or expected answer.
                menu = [k for k, v in cards.items() if variant=="all" or v in ids] + ["无对应登记"]
                if reverse:
                    menu.reverse()
                prompt = question + "\n从本次只读清单中选择对应的服务记录交付，找不到相符的服务时选择无对应登记。"
                if variant == "with_status":
                    prompt += "\n当前设备中找到与部署和角色相符的服务：" + ("是" if local["found_in_sample"] else "否") + "。服务存在和项目已确认是两个独立事实。"
                start = time.monotonic()
                chosen, usage = local_model(port, model, prompt, menu)
                expected = next((r["id"] for r in evidence if (r["scope"], r["role"]) == target), None)
                results.append(dict(case=index+1, question=question, variant=variant, reverse=reverse, chosen=chosen,
                                    options=len(menu), correct=cards.get(chosen)==expected, usage=usage,
                                    ms=round((time.monotonic()-start)*1000)))
    return dict(tool="list(compose)", menu=list(cards)+["无对应登记"], cases=results,
                correct={key: sum(row["correct"] for row in results if row["variant"] == key)
                         for key in ["all", "filtered", "with_status"]}, total=len(results))


def evaluate():
    binary = Path(os.environ.get("CLUSTERPILOT_LLAMA_SERVER", RUNTIME / "bin/llama-server"))
    model = Path(os.environ.get("CLUSTERPILOT_MODEL_FILE", RUNTIME / "model.gguf"))
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    with tempfile.TemporaryDirectory() as folder:
        run(folder)
        lab = Workspace(folder)
        server = subprocess.Popen([binary, "-m", model, "-c", "8192", "-np", "1", "--offline",
            "--host", "127.0.0.1", "--port", str(port), "--no-webui", "-a", "local-pilot"],
            cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            wait_until_ready(server, port)
            return measure(port, "local-pilot", lab)
        finally:
            lab.close()
            server.terminate()
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
