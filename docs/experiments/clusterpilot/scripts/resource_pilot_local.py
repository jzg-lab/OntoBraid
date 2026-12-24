"""Launch an explicitly installed local model, then the isolated owner interface."""
import http.client
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "artifacts/resource-pilot/runtime"


def wait_until_ready(server, port):
    until = time.monotonic() + 55
    while server.poll() is None and time.monotonic() < until:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
        try:
            connection.request("GET", "/health")
            if connection.getresponse().status == 200 and server.poll() is None:
                return
        except (OSError, http.client.HTTPException):
            pass
        finally:
            connection.close()
        time.sleep(.2)
    raise SystemExit("本机模型未能就绪。可先打开「资源任务.command」使用不带模型的页面。")


def launch():
    if sys.argv[1:] not in ([], ["--no-open"]):
        raise SystemExit("用法　python3 -B scripts/resource_pilot_local.py [--no-open]")
    os.umask(0o077)
    binary = Path(os.environ.get("CLUSTERPILOT_LLAMA_SERVER", RUNTIME / "bin/llama-server"))
    model = Path(os.environ.get("CLUSTERPILOT_MODEL_FILE", RUNTIME / "model.gguf"))
    if not binary.is_file() or not os.access(binary, os.X_OK) or not model.is_file():
        raise SystemExit("本机模型尚未准备好。请在终端指定 CLUSTERPILOT_LLAMA_SERVER 和 CLUSTERPILOT_MODEL_FILE，或打开「资源任务.command」。")
    with socket.socket() as reserved:
        reserved.bind(("127.0.0.1", 0))
        port = reserved.getsockname()[1]
    alias = os.environ.get("CLUSTERPILOT_LOCAL_MODEL", "local-pilot")
    print("正在启动本机模型，按 Control+C 关闭页面服务和模型。", flush=True)
    server = subprocess.Popen(
        [binary, "-m", model, "-c", "16384", "-np", "1", "--offline", "--host", "127.0.0.1",
         "--port", str(port), "--no-webui", "-a", alias],
        cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True)
    page = None
    try:
        wait_until_ready(server, port)
        env = dict(os.environ, CLUSTERPILOT_LOCAL_PORT=str(port), CLUSTERPILOT_LOCAL_MODEL=alias)
        page = subprocess.Popen(["bash", ROOT / "scripts/resource_pilot.sh", *sys.argv[1:]],
                                cwd=ROOT, env=env, start_new_session=True)
        while page.poll() is None:
            if server.poll() is not None:
                raise SystemExit("本机模型已退出，关闭本次服务。")
            try:
                page.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        return page.returncode
    finally:
        if page and page.poll() is None:
            os.killpg(page.pid, signal.SIGINT)
            try:
                page.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(page.pid, signal.SIGTERM)
                page.wait(timeout=5)
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)
    try:
        sys.exit(launch())
    except KeyboardInterrupt:
        print("本次服务已关闭。")
