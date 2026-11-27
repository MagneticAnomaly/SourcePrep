#!/usr/bin/env bash
# Prove that the two wheels are all a user needs.
#
# Installs them into a clean environment (no Node, no Rust toolchain, no
# checkout), starts the daemon, and loads the dashboard from it:
#
#   scripts/smoke_wheel_install.sh dist/prep-*.whl path/to/prep_engine-*.whl
#
# The other dependencies come from PyPI. The daemon runs on a spare port
# (PREP_SMOKE_PORT, default 8477) with a throwaway data directory and is
# stopped at the end. macOS and Linux only.
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "usage: $0 <prep wheel> <prep-engine wheel>" >&2
  exit 2
fi
PREP_WHEEL="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
ENGINE_WHEEL="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"
PORT="${PREP_SMOKE_PORT:-8477}"
PYTHON="${PYTHON:-python3}"
BASE="http://127.0.0.1:$PORT"

WORK="$(mktemp -d)"
PID=""
cleanup() {
  if [ -n "$PID" ]; then
    kill "$PID" 2>/dev/null || true
    wait "$PID" 2>/dev/null || true
  fi
  rm -rf "$WORK"
}
trap cleanup EXIT

# Work outside any checkout, so nothing is read from one.
cd "$WORK"

if command -v uv >/dev/null 2>&1; then
  uv venv -q venv --python "$PYTHON"
  install() { uv pip install -q --python venv/bin/python "$@"; }
else
  "$PYTHON" -m venv venv
  venv/bin/python -m pip install --quiet --upgrade pip
  install() { venv/bin/python -m pip install --quiet "$@"; }
fi

echo "==> Installing $(basename "$PREP_WHEEL")"
install "$PREP_WHEEL"

echo "==> Without the engine, serve must say how to get it"
venv/bin/python - "$PORT" "$WORK/data" <<'PY'
import os
import subprocess
import sys

port, data = sys.argv[1], sys.argv[2]
env = dict(os.environ, PREP_DATA_DIR=data)
try:
    run = subprocess.run(
        [os.path.join("venv", "bin", "prep"), "serve", "--port", port],
        env=env, capture_output=True, text=True, timeout=60,
    )
except subprocess.TimeoutExpired:
    sys.exit("FAIL: the daemon started without its engine")
out = run.stdout + run.stderr
if run.returncode == 0 or "prep[engine]" not in out:
    sys.exit(f"FAIL: expected an error naming prep[engine]; got status {run.returncode}:\n{out}")
print("    " + out.strip().splitlines()[-1])
PY

echo "==> Installing $(basename "$ENGINE_WHEEL")"
install "$ENGINE_WHEEL"

echo "==> Starting the daemon on port $PORT"
PREP_DATA_DIR="$WORK/data" venv/bin/prep serve --port "$PORT" > daemon.log 2>&1 &
PID=$!
if ! curl -fs -o /dev/null --retry 60 --retry-delay 1 --retry-connrefused "$BASE/health"; then
  echo "FAIL: the daemon did not come up" >&2
  tail -20 daemon.log >&2
  exit 1
fi

echo "==> Loading the dashboard and every file it asks for"
venv/bin/python - "$BASE" <<'PY'
import re
import sys
import urllib.request
from urllib.parse import urljoin

base = sys.argv[1]


def get(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.status, response.read()


_, body = get(base + "/ui/")
urls = [
    url
    for url in re.findall(r"""\b(?:src|href)\s*=\s*["']([^"']+)["']""", body.decode())
    if not url.startswith(("http://", "https://", "//", "data:", "#"))
]
if not any(url.endswith(".js") for url in urls):
    sys.exit("FAIL: /ui/ loads no script")
for url in urls:
    if url.startswith("/"):
        sys.exit(f"FAIL: {url} is root-absolute and cannot load under /ui")
    status, content = get(urljoin(base + "/ui/", url))
    print(f"    {status} {len(content):>9} bytes  /ui/{url.removeprefix('./')}")
status, content = get(base + "/projects")
print(f"    {status} /projects {content[:48].decode()}")
PY

echo "OK: a clean install serves the dashboard at $BASE/ui"
