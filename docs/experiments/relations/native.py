"""Exercise a temporary owner handoff on the native, policy-scoped Kernel."""

import json, subprocess, tempfile
from pathlib import Path
from lab import HERE, W, write


def run():
    with tempfile.TemporaryDirectory(dir=W) as tmp:
        file = Path(tmp) / "test.sqlite"
        file.touch(exist_ok=False)
        exe = HERE.parents[2] / "target/release/curator"
        result = json.loads(subprocess.check_output([exe, file]))
    write(W / "native.graded", [result])
    print(result)


if __name__ == "__main__":
    run()
