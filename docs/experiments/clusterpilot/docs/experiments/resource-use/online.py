"""Interactive CLI for authorized synthetic trials only. Keys never enter model context."""

import getpass
import http.client
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT.parent / n) for n in ("front-agent", "cognition")]
from provider import HOST, RemoteError, chat, transport


def probe(send, tag, labels):
    """Check availability, storing only status and usage for the synthetic prompt."""
    from workspace import write

    path = ROOT / "availability" / tag
    path.mkdir(parents=True, exist_ok=False)
    for label in labels:
        row = {"model": label}
        try:
            value, row["usage"] = chat(
                send,
                label,
                [{"role": "user", "content": '仅输出 JSON {"ok":1}。'}],
                256,
            )
            row["status"] = "ok" if json.loads(value) == {"ok": 1} else "unexpected"
        except RemoteError as e:
            row["status"] = str(e)
        except ValueError:
            row["status"] = "format"
        write(path / (label + ".json"), row)
        print(label, row["status"], row.get("usage", {}).get("served"), flush=True)
        if row["status"] in ("HTTP 401", "HTTP 402", "HTTP 403", "HTTP 429"):
            break


def models(secret):
    conn = http.client.HTTPSConnection(HOST, timeout=30)
    try:
        conn.request("GET", "/v1/models", headers={"Authorization": "Bearer " + secret})
        response = conn.getresponse()
        raw = response.read(4_000_000)
        if response.status != 200 or secret.encode() in raw:
            print("Index unavailable", response.status)
            return
        names = [x["id"] for x in json.loads(raw)["data"]]
        print(
            sorted(
                n
                for n in names
                if re.fullmatch(
                    r"(?i)(gpt-|qwen|gemini|claude|deepseek|glm-)[a-z0-9._-]{1,55}", n
                )
            )[:120]
        )
    finally:
        conn.close()


def main():
    if not sys.stdin.isatty() or not __debug__:
        sys.exit("Run in a terminal without -O")
    secret = getpass.getpass("API key (hidden): ").strip()
    send = transport(secret)
    while True:
        try:
            args = input("trial> ").split()
            if not args or args[0] == "quit":
                return
            if args == ["models"]:
                models(secret)
            elif 3 <= len(args) <= 12 and args[0] == "probe":
                if not all(
                    re.fullmatch("[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,58}", x)
                    for x in args[1:]
                ):
                    raise ValueError("bad argument")
                probe(send, args[1], args[2:])
            elif len(args) == 4 and args[0] in ("pages", "copies", "retry"):
                if not all(
                    re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,58}", x)
                    for x in args[1:]
                ):
                    raise ValueError("bad argument")
                import trials

                trials.batch(send, *args)
            else:
                print(
                    "models | probe TAG MODELS... | pages|copies TAG MODEL1 MODEL2 | retry TAG OLD_TAG GROUP | quit"
                )
        except (EOFError, KeyboardInterrupt):
            return
        except (
            OSError,
            ValueError,
            RuntimeError,
            KeyError,
            TypeError,
            http.client.HTTPException,
            RemoteError,
            subprocess.SubprocessError,
        ) as error:
            print("Stopped", type(error).__name__)
            import traceback

            traceback.print_tb(error.__traceback__, limit=6)


if __name__ == "__main__":
    main()
