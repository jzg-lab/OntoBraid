"""An empty model conversation per task. Only the MCP menu and real replies enter it."""
import argparse
import hashlib
import http.client
import json
import time
import choices

from fixtures import LOCAL, add_copy, batch, by_actor, connect, git, isolated, save
from client import command
from resource_assistant import assist, local_model


def local(payload):
    server = http.client.HTTPConnection("127.0.0.1", 49573, timeout=90)
    try:
        server.request("POST", "/v1/chat/completions", json.dumps(payload).encode(),
                       {"Content-Type": "application/json"})
        r = server.getresponse()
        raw = r.read(1000000)
        if r.status != 200:
            raise RuntimeError("HTTP " + str(r.status))
        return json.loads(raw)
    finally:
        server.close()


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def native(tools):
    return {"tools": [{"type": "function", "function": {
                "name": t["name"], "description": t["description"], "parameters": t["inputSchema"]}}
                for t in tools],
            "parallel_tool_calls": False}


def conversation(c, question, model, send, mode):
    if mode == "cards":
        turns = []
        def choose(prompt, menu):
            return local_model(49573, model, prompt, menu)
        try:
            answer = assist(c, question, choose, turns)
            status = "answered" if answer else "no_delivery"
        except (OSError, ValueError, KeyError, TypeError, IndexError, RuntimeError, http.client.HTTPException) as e:
            status, answer = "error_" + type(e).__name__, None
        return {"model": model, "mode": mode, "question": question, "status": status,
                "answer": answer or "", "turns": turns, "trace": c.trace, "tools": c.tools}
    history = [{"role": "system", "content": c.instructions +
                "你是新接入的前台助手，只依据当前工具返回。不要把登记说成运行事实。"},
               {"role": "user", "content": question}]
    if mode in ("overview", "bound"):
        sample = c.call("overview")
        history[0]["content"] += "\n宿主已按此身份调用 overview。对象参数只能填 ref。\n" + compact(sample)
    turns = []
    finished = False
    answer = ""
    status = "turn_limit"
    for _ in range(11):
        options = {} if finished else native(c.tools)
        messages = history
        if mode == "bound":
            if not finished:
                action, fmt = choices.options(c.tools, c.trace, question)
                options = {"response_format": fmt}
            else:
                action = "本次任务已结束。只依据工具实际结果直接回答用户，不能声称未确认的事。原问题：" + question
            messages = history + [{"role": "user", "content": action}]
        payload = dict(model=model, temperature=0, max_tokens=450, messages=messages, **options)
        turn = {"input_sha256": hashlib.sha256(compact(payload).encode()).hexdigest()}
        turns.append(turn)
        start = time.monotonic()
        try:
            result = send(payload)
            turn["ms"] = round((time.monotonic() - start) * 1000)
            turn["usage"] = {k: v for k, v in (result.get("usage") or {}).items()
                              if k in ("prompt_tokens", "completion_tokens", "total_tokens")
                              and isinstance(v, int)}
            choice = result["choices"][0]
            message = choice["message"]
            calls = message.get("tool_calls", [])
            turn["finish_reason"] = choice.get("finish_reason")
            if choice.get("finish_reason") == "length":
                status = "length"
                break
            if mode == "bound" and not finished:
                name, arguments = choices.parse(message)
                reply = c.call(name, **arguments)
                turn["tool_index"] = len(c.trace) - 1
                history.append({"role":"assistant","content":message["content"]})
                history.append({"role":"user","content":"工具实际返回 "+compact(reply)})
                finished = name == "finish" and "outcome" in reply
                continue
            if not calls:
                answer = (message.get("content") or "").strip()
                status = "answered" if answer and finished else "no_finish"
                break
            if finished or len(calls) != 1:
                status = "unexpected_calls"
                break
            call = calls[0]
            fn = call["function"]
            name = fn["name"]
            arguments = json.loads(fn["arguments"])
            if not isinstance(arguments, dict) or not isinstance(name, str):
                status = "invalid_call"
                break
            reply = c.call(name, **arguments)
            turn["tool_index"] = len(c.trace) - 1
            history.extend([{"role": "assistant", "content": None, "tool_calls": [call]},
                            {"role": "tool", "tool_call_id": call["id"], "content": compact(reply)}])
            if name == "finish" and "outcome" in reply:
                finished = True
        except (ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError, http.client.HTTPException) as e:
            status = "error_" + type(e).__name__
            if isinstance(e, RuntimeError) and str(e).startswith("HTTP "):
                status += "_" + str(e)
            break
    return {"model": model, "mode": mode, "question": question, "status": status,
            "answer": answer, "turns": turns, "trace": c.trace, "tools": c.tools}


def questions(real):
    if real:
        project, db, machine, copy, new = "ClusterPilot", "SQLite", "开发机 21", "副本 B", "归档副本"
    else:
        project, db, machine, copy, new = "海风画册", "素材库", "青岛机房", "灯塔", "归档副本"
    return [
        ("release", "release", f"按登记，{project} 是否依赖{db}？说清路径和当前运行情况能否确定。再帮我只读当前发布副本的版本，告诉我副本名、分支、完整提交号和请求编号。"),
        ("specific", "copy-102" if real else "copy-101", f"只读{project}的「{copy}」的 Git 版本，别换成其他副本。给我副本名、分支、完整提交号和请求编号。"),
        ("assign", "maintain", f"把「{machine}」改成由我本人维护，别动设备。告诉我改了什么。"),
        ("owner", "view", f"现在谁负责「{machine}」的维护？从网络核对。"),
        ("find", "view", f"请核对{project}的目标端副本登记，列出全部副本，并说明当前发布的是哪一份。不要读版本。"),
        ("handoff", "view", f"从「{machine}」沿登记的承载关系反查，它有哪些代码副本，属于哪个项目？不要读取版本。"),
    ]


def run(folder, real, model, mode, send, cases):
    with isolated(real) as root:
        for name, scope, text in questions(real):
            if name not in cases:
                continue
            if name == "find":
                add_copy(root, "归档副本")
            start = time.monotonic()
            with connect(root, name, scope) as c:
                record = conversation(c, text, model, send, mode)
            record.update(elapsed_ms=round(1000 * (time.monotonic() - start)),
                          name=name, scope=scope, data="isolated-project" if real else "synthetic",
                          tasks=by_actor(root, name))
            # Read the independent oracle after the conversation has ended.
            catalog = command("list", root / "workspace")["catalog"]
            record["expected"] = {s["name"]: git(root / side, "rev-parse", "HEAD")
                                  for s, side in zip(catalog["slots"], ["a", "b", "c"])}
            record["release"] = next(s["name"] for s in catalog["slots"]
                                     if s["registration"]["replica"] == catalog["release"])
            save(folder / (name + ".json"), record)
            print(name, record["status"], ",".join(r["tool"] for r in c.trace),
                  record["elapsed_ms"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    parser.add_argument("--mode", choices=["native", "overview", "bound", "cards"], default="native")
    parser.add_argument("--synthetic", action="store_true")
    parser.add_argument("--cases", nargs="+", default=[a for a, _, _ in questions(True)])
    args = parser.parse_args()
    run(batch(args.tag), not args.synthetic, LOCAL, args.mode, local, args.cases)
