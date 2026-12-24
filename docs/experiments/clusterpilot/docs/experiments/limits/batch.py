"""Optional multi-batch terminal. Only use with explicit model-service authorization."""

import argparse
import importlib

from common import ROOT, SESSIONS, TRIAL, remote, run_batch


def prepare(plan):
    if plan in (
        "contrast",
        "identity",
        "isolate",
        "worlds",
        "terms",
        "clutter",
        "factor",
        "endpoints",
        "verdict",
        "omission",
        "link_trial",
        "staged",
        "holdout",
        "bundle_trial",
        "switching",
        "front_trial",
        "signatures",
        "replicas",
        "purpose",
        "choices",
        "timeline",
        "pivots",
        "turning",
        "direction_trial",
        "redirect",
        "roles",
        "fresh",
    ):
        module = importlib.import_module(plan)
        return module.jobs(False), module.run
    from agent import run
    from design import jobs

    return jobs(plan), run


def plans():
    from audit import BUNDLES, COPIES, FRONT, LINKS, PROBES, TASKS

    names = {
        "remote": "isolate",
        "remote-names": "identity",
        "remote-link": "link_trial",
        "remote-bundles": "bundle_trial",
        "remote-front": "front_trial",
        "remote-direction": "direction_trial",
    }
    return {
        t: names.get(t, t.removeprefix("remote-"))
        for t in (*TASKS, *LINKS, *PROBES, *BUNDLES, *FRONT, *COPIES)
        if not t.startswith("local")
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument(
        "--list",
        action="store_true",
        help="print reproducible batch names without calling any service",
    )
    cli.add_argument(
        "--dry-run",
        action="store_true",
        help="prepare jobs locally and print their number, no model requests",
    )
    cli.add_argument("pairs", nargs="*", help="PLAN:TAG")
    args = cli.parse_args()
    if args.list:
        for tag, plan in plans().items():
            print(f"{plan}:{tag}")
        raise SystemExit()
    if not args.pairs or not __debug__:
        cli.error("Use --list or pass PLAN:TAG with assertions enabled.")
    if not args.dry_run and not TRIAL and (ROOT / "evidence.sha256").exists():
        cli.error("Sealed. Set CLUSTERPILOT_TRIAL to a new run name.")
    requests = []
    for pair in args.pairs:
        plan, sep, tag = pair.partition(":")
        if not sep or not tag or tag in [t for t, _, _ in requests]:
            cli.error("Each run needs a distinct PLAN:TAG.")
        if not args.dry_run and (SESSIONS / (tag + ".jsonl")).exists():
            cli.error("Output exists. Choose a new trial.")
        items, runner = prepare(plan)
        requests.append((tag, items, runner))
    if args.dry_run:
        for tag, items, _ in requests:
            print(tag, len(items))
        print("total", sum(len(items) for _, items, _ in requests))
        raise SystemExit()
    send = remote()
    for tag, items, runner in requests:
        if not run_batch(tag, items, runner, send, 3):
            break
