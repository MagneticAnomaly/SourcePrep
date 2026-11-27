#!/usr/bin/env bash
# Build the `prep` Python wheel with a working dashboard inside it.
#
# The dashboard bundle is a build artifact and is not in git, so the wheel is
# built in two steps: the bundle first, then the wheel, which picks it up.
# The wheel is checked before the script reports success.
#
#   scripts/build_wheel.sh              # -> dist/prep-<version>-py3-none-any.whl
#   scripts/build_wheel.sh --skip-ui    # reuse the bundle that is already built
#
# Needs Node 20 with `npm ci` already run at the repo root, and either `uv`
# or the Python `build` package. The daemon also needs the Rust engine, which
# is a separate wheel: `cd engine && maturin build --release`.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SKIP_UI=0
for arg in "$@"; do
  case "$arg" in
    --skip-ui) SKIP_UI=1 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

if [ "$SKIP_UI" -eq 0 ]; then
  echo "==> Building the dashboard bundle"
  (cd src/prep/dashboard && npm run build)
fi

echo "==> Building the wheel"
rm -f dist/prep-*.whl
if command -v uv >/dev/null 2>&1; then
  uv build --wheel --out-dir dist .
else
  python -m build --wheel --outdir dist .
fi

echo "==> Checking the wheel"
"${PYTHON:-python3}" tools/check_wheel.py dist/prep-*.whl
