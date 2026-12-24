#!/bin/bash
# Run a disposable sample and the read-only viewer on separate loopback origins.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if command -v rustup >/dev/null && ! rustup show active-toolchain >/dev/null 2>&1; then
    if rustup toolchain list | grep -q '^1\.89\.0-'; then
        export RUSTUP_TOOLCHAIN=1.89.0
    fi
fi
if [[ ! -d ui/node_modules/esbuild ]]; then
    npm ci --prefix ui --no-fund --no-audit
fi
npm run build --prefix ui
cargo run --locked -- serve 0 | python3 -B ../bench/lab.py --studio "$@"
