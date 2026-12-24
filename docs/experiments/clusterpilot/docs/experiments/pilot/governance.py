"""Check automatic corrections and the optional real, local Pi in separate steps."""
import argparse
import subprocess
import time

from client import command
from fixtures import LOCAL, batch, connect, isolated, log, ref, save


def exercise(folder):
    with isolated(real=False) as root:
        ws = root / "workspace"
        command("builder", ws, "unknown")
        with connect(root, "observer", "builder") as c:
            o = c.call("overview")
            reply = c.call("record_builder", device=ref(o, "白鹭中继"), project=ref(o, "海风画册"))
            assert reply["written"]
            task = c.call("finish", outcome="complete")["task"]
        before = log(root, task)
        assert len(before["log"]["operations"]) == 1
        assert before["entry"]["review"]["review"]["findings"][0]["verdict"] == "missing_evidence"
        save(folder / "before.json", {"task": before, "trace": c.trace})
        start = time.monotonic()
        try:
            note = command("explain", ws, task, 49573, LOCAL)
        except subprocess.CalledProcessError as err:
            save(folder / "model-failure.json", {"exit": err.returncode, "after": log(root, task)})
            raise
        elapsed = round(1000 * (time.monotonic() - start))
        after = log(root, task)
        again = command("explain", ws, task, 49573, LOCAL)
        save(folder / "advice.json", {"reply": note, "elapsed_ms": elapsed,
                                     "after": after, "again": again})
        assert before["log"] == after["log"] and before["entry"] == after["entry"]
        assert after["review_note"] == note["note"] == again["note"]
        assert (note["calls"], again["calls"]) == (1, 0)
        assert command("builder", ws, "no")["checked"] == task
        assert log(root, task)["entry"]["review"]["corrected"] == [{"link":52}]
        corrected = command("explain", ws, task, 49573, LOCAL)
        final = log(root, task)
        save(folder / "final.json", {"result": corrected, "final": final})
        assert not corrected["calls"] and not final["review_note"]
        assert final["entry"]["review"]["corrected"] == [{"link": 52}]
        assert len(final["log"]["operations"]) == 2
        assert final["log"]["operations"][0] == before["log"]["operations"][0]
        assert not final["verified"]
        print("Local Pi:", note, "duration", elapsed, "ms. Recheck and independent fix: 0 calls.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    args = parser.parse_args()
    exercise(batch(args.tag))
