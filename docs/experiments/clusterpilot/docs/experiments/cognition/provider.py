"""Only fixed HTTPS routes. Never persist or log credentials or free-form model output."""

import getpass
import http.client
import json
import re
import sys
import time

HOST = "api.ciyuan.fast"


class RemoteError(Exception):
    pass


def transport(secret):
    if not secret.isascii() or not secret.strip():
        raise ValueError("Invalid credential format")

    def send(payload, *, read_timeout=65):
        if read_timeout not in (65, 180):
            raise ValueError("Unsupported experiment timeout")
        con = http.client.HTTPSConnection(HOST, timeout=65)
        try:
            con.request(
                "POST",
                "/v1/chat/completions",
                json.dumps(payload).encode(),
                {
                    "Authorization": "Bearer " + secret,
                    "Content-Type": "application/json",
                },
            )
            if read_timeout != 65:
                con.sock.settimeout(read_timeout)
            response = con.getresponse()
            raw = response.read(4_000_000)
            if response.status != 200:
                raise RemoteError("HTTP " + str(response.status))
            if secret.encode() in raw:
                raise RemoteError("unexpected response")
            return json.loads(raw)
        except (OSError, ValueError, http.client.HTTPException) as e:
            raise RemoteError(type(e).__name__) from None
        finally:
            con.close()

    return send


def chat(send, model, messages, limit=160):
    opts = {"model": model, "messages": messages, "max_tokens": limit, "temperature": 0}
    start = time.monotonic()
    result = send(opts)
    if not isinstance(result, dict):
        raise RemoteError("unexpected schema")
    usage = result.get("usage") or {}
    if not isinstance(usage, dict) or any(
        type(usage.get(k)) is not int
        for k in ("prompt_tokens", "completion_tokens", "total_tokens")
    ):
        raise RemoteError("missing usage")
    cost = {
        k: v
        for k, v in usage.items()
        if k in ("prompt_tokens", "completion_tokens", "total_tokens", "cost")
        and type(v) in (int, float)
    }
    cost["elapsed_ms"] = round(1000 * (time.monotonic() - start))
    label = str(result.get("model", ""))
    cost["served"] = label if re.fullmatch(r"[\w./:+-]{1,100}", label) else "unreported"
    try:
        answer = result["choices"][0]["message"].get("content") or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        raise RemoteError("unexpected schema") from None
    if not isinstance(answer, str):
        raise RemoteError("unexpected schema")
    return answer, cost


if __name__ == "__main__":
    # Imports in the runner must see the same RemoteError class as this CLI.
    sys.modules["provider"] = sys.modules[__name__]
    if not sys.stdin.isatty():
        sys.exit("Run in a terminal with hidden input.")
    send = transport(getpass.getpass("API key (hidden): ").strip())
    while True:
        try:
            args = input("lab> ").split()
            if not args or args[0] == "quit":
                break
            if args[0] == "run" and len(args) == 4:
                import experiment

                experiment.run(send, *args[1:])
            else:
                print("run MODEL pilot|main|inline|extras NEW_TAG  or  quit")
        except (EOFError, KeyboardInterrupt):
            break
        except RemoteError as e:
            print("request failed", e)
        except (ValueError, OSError, RuntimeError) as e:
            print("Run failed", type(e).__name__)
