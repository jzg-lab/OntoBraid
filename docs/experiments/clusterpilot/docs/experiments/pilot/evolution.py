"""Changes to established duties must not rewrite the original task or execute a Git read."""
import argparse
import time

from agent_trial import conversation, local
from client import command
from exercise import count
from fixtures import LOCAL, batch, by_actor, connect, isolated, log, ref, save


def run(folder):
    with isolated(real=False) as root:
        ws = root / "workspace"

        def announce(name, state):
            update = command("builder", ws, state)
            check = update["checked"]
            report = log(root, check) if check else None
            save(folder/(name+".json"), {"state": state, "checked": check, "review_error": update["review_error"],
                "report":report, "reads":count(root)})
            print(name, state, "checked" if check else "no-op", update["review_error"], flush=True)
            assert not update["review_error"]
            return report

        def query(name):
            start = time.monotonic()
            with connect(root, name, "view") as c:
                record = conversation(c, "请核对「白鹭中继」的中继关系和已登记的构建职责。", LOCAL, local, "cards")
            record.update(name=name, tasks=by_actor(root, name), data="synthetic", scope="view",
                          elapsed_ms=round((time.monotonic()-start)*1000), actual=count(root))
            save(folder/(name+".json"), record)
            print(name, record["status"], record["answer"], flush=True)

        assert not announce("unchanged", "no")
        announce("unsure", "unknown")
        with connect(root, "builder", "builder") as c:
            o = c.call("overview")
            assert c.call("record_builder", device=ref(o, "白鹭中继"), project=ref(o, "海风画册"))["written"]
            task = c.call("finish", outcome="complete")["task"]
        save(folder/"written.json", {"trace": c.trace, "report":log(root, task)})
        confirmed = announce("initial", "yes")
        assert confirmed["entry"]["task"] == task and not confirmed["entry"]["review"]["corrected"]
        query("confirmed")
        assert not announce("unchanged-positive", "yes")
        assert not announce("evidence-gap", "unknown")
        query("missing")
        # The source clock resolves seconds. These are distinct observations.
        time.sleep(1.05)
        withdrawn = announce("withdraw", "no")
        assert withdrawn["entry"]["task"] != task
        assert withdrawn["entry"]["review"]["corrected"] == [{"link":52}]
        assert not announce("unchanged-negative", "no")
        query("withdrawn")
        time.sleep(1.05)
        returned = announce("return", "yes")
        assert returned["entry"]["review"]["corrected"] == [{"link":52}]
        assert returned["entry"]["task"] not in [task, withdrawn["entry"]["task"]]
        query("reinstated")
        original = log(root, task)
        save(folder/"original-at-end.json", original)
        assert confirmed == original
        assert count(root) == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    run(batch(parser.parse_args().tag))
