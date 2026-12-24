#!/bin/bash
# This launcher only serves the disposable sample, never an existing workspace.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

if [[ ! -d ui/node_modules/esbuild ]]; then
  echo '请先在项目根目录执行 npm ci --prefix ui 安装页面依赖。' >&2
  exit 1
fi
if command -v rustup >/dev/null && ! rustup show active-toolchain >/dev/null 2>&1; then
  if rustup toolchain list | grep -q '^1\.89\.0-'; then
    export RUSTUP_TOOLCHAIN=1.89.0
  fi
fi
node ui/cognition/build.mjs
cargo build --locked --manifest-path node-rs/Cargo.toml --example cognition_world
node-rs/target/debug/examples/cognition_world serve 0 |
  python3 -B scripts/cognition_dev.py --atlas "$@"
