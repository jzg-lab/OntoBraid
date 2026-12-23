"""Try one new driver on a disposable checkout without altering any judge or product."""

from pathlib import Path
import hashlib, os, subprocess, sys

EXPECTED = "55aa9b35fb1844968182f51e34f7f30ed4e78b443fdb37d699e10acc7c9890fc"


def run(root, source, tag, repeat, shape=str, report_only=False):
    host = root / "host"
    if not (host / ".git").is_dir() or host.is_symlink():
        raise ValueError("isolated clone required")
    if (
        subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=host, text=True
        ).strip()
        != "314c49648334b24bbf0da8e8444c761fe8e99122"
    ):
        raise ValueError("wrong host")
    work = host / "docs/experiments/benchmark"
    file = work / "continuity.py"
    if (
        file.is_symlink()
        or file.resolve() != host.resolve() / "docs/experiments/benchmark/continuity.py"
    ):
        raise ValueError("driver must belong to the isolated checkout")
    original = file.read_bytes()
    if hashlib.sha256(original).hexdigest() != EXPECTED:
        raise ValueError("unexpected local edits")
    patched = original.decode()
    before = '        record["prompts"].append(prompt)'
    extra = """        proposed = review(case["question"], slot["name"], case["day"], visible)
        prompt += "\\n交接核对结果为" + json.dumps(proposed, ensure_ascii=False)
        prompt += "。核对后按此结构返回判断及全部依据，保持资料编号。"
"""
    if report_only:
        extra = """        proposed = review(case["question"], slot["name"], case["day"], visible)
        source_lines = [x for x in visible if x["编号"] in proposed["依据"]]
        prompt = ("请转述当前交接核对的状态和证据编号，原样保留未知或不成立。" +
                  "编号为无时返回无，不添加编号。交接核对的依据原文如下。\\n" +
                  json.dumps(source_lines, ensure_ascii=False) + "\\n核对状态及证据编号\\n" +
                  json.dumps(proposed, ensure_ascii=False))
"""
    gate = '        if decision["判断"] == "成立":'
    if patched.count(before) != 1 or patched.count(gate) != 1:
        raise ValueError("unexpected driver")
    patched = patched.replace(before, extra + before).replace(
        gate, '        if decision["判断"] == "成立" and decision == proposed:'
    )
    # Include the whole source in the original driver's fingerprint.
    patched += "\n\n" + shape(source.read_text())
    frozen = root / (tag + "-driver.py")
    with frozen.open("x") as out:
        out.write(patched)
    try:
        file.write_text(patched)
        subprocess.run(
            [
                "python3",
                "-B",
                "bench.py",
                "run",
                tag,
                "--profile",
                "full",
                "--only",
                "continuity",
                "--repeat",
                str(repeat),
            ],
            cwd=work,
            check=True,
        )
        subprocess.run(
            ["python3", "-B", "bench.py", "audit", tag], cwd=work, check=True
        )
    finally:
        if file.read_text() == patched:
            file.write_bytes(original)
        else:
            raise RuntimeError(
                "Concurrent driver change. Inspect the isolated checkout."
            )


if __name__ == "__main__":
    run(
        Path(os.environ["BENCH_ROOT"]),
        Path(__file__).with_name(sys.argv[1]),
        sys.argv[2],
        int(sys.argv[3]),
    )
