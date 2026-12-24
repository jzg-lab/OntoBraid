"""ClusterPilot's local experiment CLI. Run with Python 3.9+ from any directory."""
import argparse
from contextlib import contextmanager
import os
import signal
import subprocess
import sys
import time

import grading
from variants import CHOICES, compatible
from protocol import (ROOT, check, current_bank, directory, evidence_path, load_run, needs_model, origin,
                      read, score, seal, sources, subset, timestamp, write)


def build(bank):
    # Use the same default as the local pilot launcher, including when the
    # terminal was opened by Finder. Keep an explicit choice from the operator.
    os.environ.setdefault("RUSTUP_TOOLCHAIN", "1.89.0")
    os.environ["PATH"] = os.pathsep.join([os.environ["PATH"], os.path.expanduser("~/.cargo/bin"),
                                           "/opt/homebrew/bin", "/usr/local/bin"])
    suites = {c["suite"] for c in bank["cases"]}
    if suites & {"service", "agent", "review"}:
        check(not os.environ.get("CLUSTERPILOT_PILOT_BINARY"), "请取消外部二进制覆盖，使用本仓库的构建")
        subprocess.run(["node", "ui/cognition/build.mjs"], cwd=ROOT, check=True)
        subprocess.run(["cargo", "build", "--locked", "--manifest-path", "node-rs/Cargo.toml",
                        "--example", "cognition_world"], cwd=ROOT, check=True)
    if "kernel" in suites or suites & {"design", "memory"}:
        for package, selected in (("limits", "kernel" in suites), ("benchmark", suites & {"design", "memory"})):
            if selected:
                subprocess.run(["cargo", "build", "--locked", "--release", "--manifest-path",
                                "docs/experiments/" + package + "/Cargo.toml", "--target-dir",
                                "docs/experiments/limits/target"], cwd=ROOT, check=True)


@contextmanager
def deadline(seconds):
    def expired(*_):
        raise TimeoutError("experiment")
    handler = signal.signal(signal.SIGALRM, expired)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, handler)


def run(args, bank):
    if os.environ.get("CARGO_TARGET_DIR"):
        os.environ["CARGO_TARGET_DIR"] = os.path.abspath(os.environ["CARGO_TARGET_DIR"])
    import design
    import network
    import resources
    from fixtures import portable

    folder = directory(args.tag)
    check(not folder.exists(), "批次已存在，旧记录不可覆盖")
    check(args.repeat >= 1, "至少运行一次")
    need_model = any(needs_model(c) for c in bank["cases"])
    check(compatible(bank["cases"], args.variant), "请单独选择记忆题或普通前台题对应的变量")
    before = sources(bank)
    build(bank)
    protocol = origin(bank, args.profile, args.variant, args.repeat)
    check(protocol["source"] == before, "构建期间代码改变，请重新运行")
    os.umask(0o077)
    folder.mkdir(parents=True)
    (folder / "raw").mkdir()
    write(folder/"protocol.json", protocol)
    write(folder/"bank.json", bank)
    rows = []
    with resources.sandbox() as cache, resources.local_server(need_model) as port:
        for attempt in range(1, args.repeat + 1):
            for case in bank["cases"]:
                record = {"id": case["id"], "attempt": attempt, "started": timestamp()}
                start = time.monotonic()
                try:
                    with deadline(180 if needs_model(case) else 60):
                        if case["suite"] == "kernel":
                            network.run(case, record)
                        elif case["suite"] in ("design", "memory"):
                            design.run(case, record)
                        else:
                            resources.run(cache, case, bank["scenes"][case["scene"]], record, port, args.variant)
                except Exception as exc:
                    record["error"] = type(exc).__name__
                    # Keep a source location without paths, exception text or runtime arguments.
                    tb = exc.__traceback__
                    while tb.tb_next:
                        tb = tb.tb_next
                    record["location"] = [os.path.basename(tb.tb_frame.f_code.co_filename), tb.tb_lineno]
                record["wall_ms"] = round(1000 * (time.monotonic()-start))
                file = evidence_path(folder, case, attempt)
                write(file, portable(record))
                row = score(case, bank, read(file), attempt)
                rows.append(row)
                print(attempt, row["id"], row["result"], row["error"] or "", " ".join(row["issues"]), flush=True)
    metrics = grading.summarize(rows)
    write(folder/"metrics.json", metrics)
    end = dict(ended=timestamp(), attempts=len(rows), source_unchanged=sources(bank) == before)
    write(folder/"finish.json", end)
    with (folder/"evidence.sha256").open("x") as f:
        f.write(seal(folder, bank, args.repeat))
    check(end["source_unchanged"], "运行中有相关源文件变化，已保留原件，请勿作基线")
    summary(load_run(args.tag))
    if any(row["error"] for row in rows):
        return 2
    if args.strict and any(row["result"] != "pass" for row in rows):
        return 1
    return 0


def summary(data):
    m = data["metrics"]
    print(data["tag"], "题目", m["stability"], "总尝试", len(m["events"]))
    for s, row in m["by_suite"].items():
        print(f'{s}  {row["passed"]}/{row["attempts"]}  关键异常 {row["critical"]}  实验异常 {row["errors"]}')
    check(data["finish"]["source_unchanged"], "运行期间相关源文件变化")


def main():
    parser = argparse.ArgumentParser(description="在隔离工作区验证认知网络和资源使用。")
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("list", "run"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--profile", choices=["quick", "dev", "full"], default="dev" if name == "run" else "full")
        cmd.add_argument("--only", default="", help="题号、组名、难度或分集，逗号分隔，取并集")
        if name == "run":
            cmd.add_argument("tag")
            cmd.add_argument("--repeat", type=int, default=1)
            cmd.add_argument("--variant", choices=CHOICES, default="standard")
            cmd.add_argument("--strict", action="store_true", help="只要有一道未通过就返回 1")
    cmd = sub.add_parser("audit")
    cmd.add_argument("tags", nargs="*")
    cmd.add_argument("--all", action="store_true", help="核对全部批次，未完成的批次也会报出")
    cmd.add_argument("--hash-only", action="store_true", help="验原件，不复算旧版判卷器")
    cmd = sub.add_parser("rescore", help="用当前判卷器重算，保留原判与原件，不增加实验次数")
    cmd.add_argument("tags", nargs="+")
    cmd.add_argument("--reason", required=True, help="复算原因，会保存在管理员档案中")
    cmd = sub.add_parser("compare")
    cmd.add_argument("base")
    cmd.add_argument("new")
    cmd.add_argument("--gate", action="store_true")
    cmd.add_argument("--json", action="store_true")
    sub.add_parser("admin", help="启动独立的本机管理员后台")
    args = parser.parse_args()
    if args.action in ("list", "run"):
        bank = subset(current_bank(), args.profile, args.only)
        if args.action == "list":
            for case in bank["cases"]:
                print(case["id"], case["suite"], case["split"], case["level"], case["question"])
            print(len(bank["cases"]), "题")
            return 0
        return run(args, bank)
    if args.action == "rescore":
        from rescore import rescore
        for tag in args.tags:
            rescore(tag, args.reason)
        return 0
    if args.action == "audit":
        from protocol import RUNS
        check(bool(args.tags) != args.all, "请选择一组批次名或 --all")
        if args.all:
            args.tags = sorted(f.name for f in RUNS.iterdir() if f.is_dir() and not f.name.startswith("."))
            check(args.tags, "还没有批次")
        errors = False
        for tag in args.tags:
            try:
                data = load_run(tag, not args.hash_only, original=args.hash_only)
                summary(data)
                errors |= bool(data["metrics"]["stability"].get("error"))
            except (ValueError, KeyError, TypeError, OSError) as exc:
                print(tag, "未通过校验", exc, file=sys.stderr)
                errors = True
        return 2 if errors else 0
    if args.action == "compare":
        from compare import compare_command
        return compare_command(args)
    if args.action == "admin":
        from admin import serve
        return serve()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        print("实验未通过校验", exc, file=sys.stderr)
        sys.exit(2)
