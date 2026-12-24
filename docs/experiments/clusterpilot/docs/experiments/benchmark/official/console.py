"""Run once in the prepared private work root. The smoke path is completely offline."""

import argparse
import getpass
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("mode", choices=["smoke", "full"])
    parser.add_argument("tag")
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    w = args.work.resolve()
    if not args.tag.isalnum() or (w / args.tag).exists() or not 1 <= args.workers <= 25:
        parser.error("use a new alphanumeric tag and 1..25 workers")
    os.umask(0o077)
    os.chdir(w / "meta")
    os.environ.update(
        HOME=str(w / "home"),
        TMPDIR=str(w / "tmp"),
        MEM0_TELEMETRY="False",
        HF_HUB_OFFLINE="1",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
        TOKENIZERS_PARALLELISM="false",
    )
    sys.path[:0] = [
        str(Path(__file__).resolve().parents[2] / "cognition"),
        str(w / "meta"),
    ]
    import provider
    import launch

    send = None
    if args.mode == "full":
        if not sys.stdin.isatty():
            parser.error("use a terminal with hidden input")
        send = provider.transport(getpass.getpass("Gateway key (hidden): ").strip())
        label = launch.PLAN["model"]
        reply = send(
            dict(
                model=label,
                messages=[dict(role="user", content="Reply with the single word OK")],
                temperature=0,
                thinking={"type": "disabled"},
                max_tokens=10,
            )
        )
        if (
            reply.get("model") != label
            or reply["choices"][0]["message"]["content"].strip() != "OK"
        ):
            raise RuntimeError("Model check failed")
    launch.start(send, w, args.mode, args.tag, args.workers)


if __name__ == "__main__":
    main()
