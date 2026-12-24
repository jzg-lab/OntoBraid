#!/bin/bash
# Default to private snapshots. --local explicitly binds one existing Git
# checkout without cloning it or conferring a release role.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export PATH="$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
export RUSTUP_TOOLCHAIN="${RUSTUP_TOOLCHAIN:-1.89.0}"
bin="${CARGO_TARGET_DIR:-$PWD/node-rs/target}/debug/examples/cognition_world"

prepare() {
  local root="$1"
  mkdir -p "$(dirname "$root")"
  mkdir -m 700 "$root"
  root="$(cd "$root" && pwd -P)"
  for copy in a b; do
    git -c core.hooksPath=/dev/null -c protocol.allow=never -c protocol.file.allow=always \
      clone --quiet --local --no-hardlinks --single-branch -- "$PWD" "$root/$copy"
  done
  # Both copies deliberately have the same branch and commit.
  python3 -B - "$root" <<'PY'
import json, pathlib, re, sys
home = pathlib.Path(sys.argv[1])
for snapshot in ["a", "b"]:
    cargo = (home / snapshot / "node-rs" / "Cargo.toml").read_text(encoding="utf8")
    if not re.search(r'^rusqlite\s*=.*"bundled"', cargo, re.M):
        sys.exit("未在副本中核实 rusqlite 的 bundled 依赖，请重新核对项目登记。")
manifest = {
    "project": "ClusterPilot", "dependency": "SQLite",
    "host": "开发机 21", "relay": "香港中继（隔离登记）", "relay_builds": False,
    "copies": [
        {"name": "副本 A", "path": str(home / "a"), "release": True},
        {"name": "副本 B", "path": str(home / "b")}
    ]
}
(home / "registration.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf8")
PY
  "$bin" pilot init "$root/workspace" "$root/registration.json" >/dev/null
  echo "隔离项目已登记 · $(git -C "$root/a" rev-parse --short HEAD)"
}

if [[ ! -d ui/node_modules/esbuild ]]; then
  echo '请先在项目根目录执行 npm ci --prefix ui 安装页面依赖。' >&2
  exit 1
fi
node ui/cognition/build.mjs
cargo build --locked --manifest-path node-rs/Cargo.toml --example cognition_world
if [[ "${1:-}" == init && $# == 2 ]]; then
  prepare "$2"
  exit 0
fi
if [[ "${1:-}" == --local && ( $# == 2 || ( $# == 3 && "$3" == --no-open ) ) ]]; then
  checkout="$2"
  shift 2
  if [[ "$checkout" != /* || ! -d "$checkout/.git" ]]; then
    echo '请指定带独立 .git 目录的工作树绝对路径。' >&2
    exit 1
  fi
  if [[ "$(cd "$checkout" && pwd -P)" != "$checkout" ]]; then
    echo '请使用规范的工作树绝对路径，不含符号链接或末尾斜杠。' >&2
    exit 1
  fi
  fingerprint="$(printf '%s' "$checkout" | shasum -a 256 | cut -d' ' -f1)"
  root="${CLUSTERPILOT_CHECKOUT_HOME:-$HOME/Library/Application Support/ClusterPilot/LocalProjects}"
  mkdir -p "$root"
  workspace="$root/$fingerprint"
  "$bin" pilot local "$workspace" "$checkout" >/dev/null
  echo "本机项目 · $checkout"
  echo "认知工作区 · $workspace"
  echo '只读本机 Git 引用。按 Control+C 退出，认知和任务记录保留。'
  "$bin" pilot serve "$workspace" 0 | python3 -B scripts/cognition_dev.py "$@"
  exit 0
fi
if [[ $# -gt 1 || ( $# == 1 && "${1:-}" != --no-open ) ]]; then
  echo "用法：bash scripts/resource_pilot.sh [--no-open | init NEW_DIR | --local ABSOLUTE_CHECKOUT [--no-open]]" >&2
  exit 1
fi
root="${CLUSTERPILOT_PILOT_HOME:-$PWD/artifacts/resource-pilot/local}"
if [[ ! -e "$root" ]]; then
  prepare "$root"
elif [[ ! -f "$root/workspace/pilot.kind" ]]; then
  echo '已有目录中没有完整的资源工作区。请先保留原目录，再用 CLUSTERPILOT_PILOT_HOME 指定一个新目录。' >&2
  exit 1
fi
echo "本机隔离工作区 · $root/workspace"
echo "页面可查登记副本的 Git 版本、修改本地维护分工、核对任务。按 Control+C 退出，工作区保留。"
serve() {
  if [[ -n "${CLUSTERPILOT_LOCAL_MODEL:-}" || -n "${CLUSTERPILOT_LOCAL_PORT:-}" ]]; then
    : "${CLUSTERPILOT_LOCAL_MODEL:?请指定本机模型名}"
    : "${CLUSTERPILOT_LOCAL_PORT:?请指定本机模型端口}"
    echo '已启用本机只读助手。提问会将问题和可见结果交给指定的本机模型。' >&2
    "$bin" pilot serve "$root/workspace" 0 "$CLUSTERPILOT_LOCAL_PORT" "$CLUSTERPILOT_LOCAL_MODEL"
  else
    "$bin" pilot serve "$root/workspace" 0
  fi
}
serve | python3 -B scripts/cognition_dev.py "$@"
