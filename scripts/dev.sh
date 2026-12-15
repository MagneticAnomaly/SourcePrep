#!/bin/bash
# Prep Development Server Launcher
# Launches all development services with automatic port cleanup

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Prevent huggingface/tokenizers fork-after-parallelism deadlock.
# When tokenizers' Rust threads are initialized and the daemon then
# spawns a subprocess (via subprocess.run, ProcessPoolExecutor, etc.),
# the child can deadlock on duplicated mutex state — symptom is the
# daemon silently hanging mid-stage with no traceback. Setting this
# in the env before Python starts disables the threading at init.
export TOKENIZERS_PARALLELISM=false
# Do not send ~/.cache/huggingface/token on the metadata HEADs the embedder
# makes at load. Not HF_HUB_OFFLINE, which also breaks the dashboard's
# model-download button. Found 2026-09-22 (Halbert security findings §11).
export HF_HUB_DISABLE_IMPLICIT_TOKEN=1

# The watchdog started below; empty until then, whatever the environment says.
DAEMON_PID=""

# Succeed while DAEMON_PID is still the watchdog this script started: alive,
# a child of this shell, and running daemon_watchdog.sh. A watchdog that has
# exited (5 fast crashes, its stop file) leaves a pid the system may give to
# anything.
own_watchdog() {
    [ -n "$DAEMON_PID" ] || return 1
    [ "$(ps -o ppid= -p "$DAEMON_PID" 2>/dev/null | tr -d ' ')" = "$$" ] || return 1
    ps -o args= -p "$DAEMON_PID" 2>/dev/null | grep -q 'daemon_watchdog[.]sh'
}

# F-81: Ensure the daemon watchdog and all dev-server children die when
# dev.sh exits (Ctrl-C, SIGTERM, normal exit). Without this the watchdog
# survives the script teardown and keeps respawning the daemon.
cleanup_all() {
    # Disable the trap so we don't recurse
    trap - EXIT INT TERM HUP
    log_info "Shutting down all services..."
    # Stop only this script's watchdog and the daemon it started. Not by
    # pattern (pkill -f daemon_watchdog.sh) or the shared stop file, which
    # reach every watchdog on the Mac, other worktrees' too. When the
    # launchagent's daemon serves the port instead, it is not ours to kill.
    if own_watchdog; then
        local own
        own=$(pgrep -P "$DAEMON_PID" 2>/dev/null | tr '\n' ' ')
        # Its TERM trap stops its daemon.
        kill "$DAEMON_PID" 2>/dev/null || true
        stop_pids "$DAEMON_PID" $own
    fi
    # Kill processes on known dev ports
    kill_port $DASHBOARD_PORT
    kill_port $STORYBOOK_PORT
    kill_port $STORYBOOK_PUBLIC_PORT
    kill_port $MARKETING_PORT
    kill_port $DOCS_PORT
    kill_port $SUPPORT_PORT
    kill_port $PAYMENTS_PORT
    # Kill all our direct children (dashboard, storybook, websites)
    pkill -P $$ 2>/dev/null || true
    log_success "All services stopped"
}

# The dev page ports and their origins live in dev_origins.sh, which the
# launchagent installer shares, so both supervisors allow the same pages.
source "$SCRIPT_DIR/dev_origins.sh"

# Port definitions
DAEMON_PORT=8400
DASHBOARD_PORT=$PREP_DEV_DASHBOARD_PORT
STORYBOOK_PORT=$PREP_DEV_STORYBOOK_PORT
STORYBOOK_PUBLIC_PORT=$PREP_DEV_STORYBOOK_PUBLIC_PORT
MARKETING_PORT=3000
DOCS_PORT=3001
SUPPORT_PORT=3002
PAYMENTS_PORT=3003

# The daemon refuses writes and CORS reads from browser origins it does not
# know (src/prep/api/security.py); dev_origins.sh lists the dev pages that
# call it. The daemon inherits this through the watchdog started below. An
# existing PREP_DEV_ORIGINS is kept and extended.
export PREP_DEV_ORIGINS="${PREP_DEV_ORIGINS:+$PREP_DEV_ORIGINS,}$(prep_dev_origins)"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

log_info() { echo -e "${CYAN}[INFO]${NC} $1"; }
log_success() { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Kill the process listening on a port, if there is one. Listeners only:
# `lsof -i :PORT` also lists every client connected to the port (browsers on
# the dashboard, the mcp-remote bridges of Claude's apps, the vite proxy),
# and an app whose bridge is killed does not start it again.
kill_port() {
    local port=$1
    local pid=$(lsof -nP -t -iTCP:"$port" -sTCP:LISTEN 2>/dev/null | tr '\n' ' ' || true)
    if [ -n "$pid" ]; then
        log_warn "Port $port in use by PID $pid- killing..."
        kill -9 $pid 2>/dev/null || true
        sleep 0.5
        log_success "Port $port freed"
    fi
}

# Wait up to 10 s for the given pids to exit, then SIGKILL the ones still
# running the command they ran when passed in; a pid that exited in the
# meantime may belong to something else by then. A daemon in uvicorn's
# graceful shutdown waits up to PREP_SHUTDOWN_GRACE_SEC (5 s) for requests
# still open (a stalled one, an MCP tool call in flight; /events and /mcp/sse
# end themselves) and then runs the app's shutdown.
pid_args() {
    ps -o args= -p "$1" 2>/dev/null | sed 's/^ *//; s/ *$//'
}
stop_pids() {
    local pid args snap="" left i=0
    for pid in "$@"; do
        args=$(pid_args "$pid")
        [ -n "$args" ] || continue
        snap="$snap$pid $args
"
    done
    [ -n "$snap" ] || return 0
    while [ $i -lt 20 ]; do
        left=""
        while read -r pid args; do
            [ -n "$pid" ] || continue
            if [ "$(pid_args "$pid")" = "$args" ]; then left="$left $pid"; fi
        done <<EOF_SNAP
$snap
EOF_SNAP
        [ -n "$left" ] || return 0
        sleep 0.5
        i=$((i + 1))
    done
    log_warn "PID$left did not exit in 10 s - killing..."
    kill -9 $left 2>/dev/null || true
}

# Say what the launchagent will do while this script's watchdog runs, when it
# is loaded. An agent installed before 2026-11-27 has no
# daemon_supervisor_lib.sh, or one without sup_wait_for_free_port, and does
# not wait for the watchdog's daemon; nor does one whose bootstrap was rolled
# back to before then, beside a newer lib it never calls.
warn_about_launchagent() {
    local agent_dir="$HOME/.local/share/sourceprep/launchagent"
    launchctl list 2>/dev/null |
        awk '$3 == "com.magneticanomaly.sourceprep.daemon" { f = 1 } END { exit !f }' || return 0
    if ! grep -q '^sup_wait_for_free_port()' "$agent_dir/daemon_supervisor_lib.sh" 2>/dev/null ||
        ! grep -q 'sup_wait_for_free_port' "$agent_dir/launchagent_bootstrap.sh" 2>/dev/null; then
        log_warn "The SourcePrep launchagent is loaded, and its scripts in $agent_dir predate 2026-11-27, so it does not wait for this watchdog's daemon: it starts a daemon every 10-40 s that cannot bind. Re-run scripts/install_launchagent.sh to update it, or stop it with scripts/install_launchagent.sh --unload."
        return 0
    fi
    log_warn "The SourcePrep launchagent is loaded and also supervises :$DAEMON_PORT. Whichever daemon binds first serves; the other supervisor waits. To have this watchdog's daemon serve, run scripts/install_launchagent.sh --unload: the agent's daemon stops with it, and this watchdog starts its own within about 20 s."
    if ! cmp -s "$SCRIPT_DIR/launchagent_bootstrap.sh" "$agent_dir/launchagent_bootstrap.sh" ||
        ! cmp -s "$SCRIPT_DIR/daemon_supervisor_lib.sh" "$agent_dir/daemon_supervisor_lib.sh"; then
        log_warn "The launchagent's scripts in $agent_dir differ from this checkout's; re-run scripts/install_launchagent.sh to update it."
    fi
}

# Stop the services on Ctrl-C, TERM, HUP or exit, and on a signal also stop
# this script: cleanup_all clears the traps and returns, and main used to
# carry on from where the signal came in and start everything with no trap
# left, so a second Ctrl-C left the watchdog and its daemon running.
set_traps() {
    trap cleanup_all EXIT
    trap 'cleanup_all; exit 130' INT
    trap 'cleanup_all; exit 143' TERM
    trap 'cleanup_all; exit 129' HUP
}

# Start the daemon's watchdog in the background and set DAEMON_PID. Without
# PREP_SUPERVISOR_SPAWN_LOCK: that setting is for the tests, and a value
# exported in this shell would put the watchdog's spawn lock somewhere the
# launchagent's is not, so both could start a daemon at once.
start_watchdog() {
    (
        unset PREP_SUPERVISOR_SPAWN_LOCK
        PROJECT_ROOT="$PROJECT_ROOT" DAEMON_PORT="$DAEMON_PORT" exec "$SCRIPT_DIR/daemon_watchdog.sh"
    ) &
    DAEMON_PID=$!
}

# Check if nvm is available and load it
load_nvm() {
    export NVM_DIR="$HOME/.nvm"
    if [ -s "$NVM_DIR/nvm.sh" ]; then
        source "$NVM_DIR/nvm.sh"
        return 0
    elif [ -s "/usr/local/opt/nvm/nvm.sh" ]; then
        source "/usr/local/opt/nvm/nvm.sh"
        return 0
    else
        log_error "nvm not found. Please install nvm or ensure Node 20+ is available."
        return 1
    fi
}


# Main
main() {
    echo ""
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║              Prep Development Environment                  ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo ""

    set_traps
    cd "$PROJECT_ROOT"

    # Kill any existing processes on our ports
    log_info "Cleaning up ports..."
    kill_port $DAEMON_PORT
    # Kill orphaned prep processes that may not be listening on a port.
    # MCP processes hold SQLite connections to prep_settings.db — if they
    # have uncommitted transactions, the daemon can't write to the DB.
    # These patterns match `prep.cli serve` and `prep serve` daemons on every
    # port, `prep mcp` console-script servers and every daemon_watchdog.sh
    # on the Mac, not only this checkout's; a daemon started as -m
    # prep.server, uvicorn or the app's prep-daemon, or an MCP server run as
    # -m prep.cli mcp, is missed. Run right after the :DAEMON_PORT kill, a
    # second or so before the launchagent (if loaded) starts its next
    # daemon, so that daemon survives and the watchdog started below waits
    # for it.
    pkill -f "prep.cli serve" 2>/dev/null || true
    pkill -f "prep serve" 2>/dev/null || true
    pkill -f "prep mcp" 2>/dev/null || true
    pkill -f "daemon_watchdog.sh" 2>/dev/null || true
    kill_port $DASHBOARD_PORT
    kill_port $STORYBOOK_PORT
    kill_port $STORYBOOK_PUBLIC_PORT
    kill_port $MARKETING_PORT
    kill_port $DOCS_PORT
    kill_port $SUPPORT_PORT
    kill_port $PAYMENTS_PORT
    log_success "All ports cleared"
    echo ""

    # Load nvm and switch to correct Node version
    log_info "Loading Node.js environment..."
    if load_nvm; then
        if [ -f ".nvmrc" ]; then
            nvm use 2>/dev/null || nvm install
        fi
        log_success "Node $(node --version) active"
    fi
    echo ""

    # Start Prep Daemon
    log_info "Starting Prep daemon on port $DAEMON_PORT..."
    # F-81: Launch under a watchdog so crash tracebacks are captured
    # (/tmp/prep_daemon_logs/daemon_<ts>.log) and the daemon respawns
    # automatically. history.log records every spawn/exit with exit code
    # + last 40 lines of that run's log so you can see WHY it died.
    # Bails after 5 consecutive fast crashes (<30s uptime) to avoid thrash.
    # If the launchagent (scripts/install_launchagent.sh) is loaded too, it
    # respawns the daemon killed above, and whichever daemon binds first
    # serves (usually the agent's, started while this script loaded nvm):
    # the other supervisor waits and takes over when it goes away.
    warn_about_launchagent
    start_watchdog
    sleep 3
    if kill -0 $DAEMON_PID 2>/dev/null; then
        log_success "Prep daemon running under watchdog (PID: $DAEMON_PID, logs: /tmp/prep_daemon_logs/)"
    else
        log_error "Prep daemon watchdog failed to start"
    fi
    echo ""

    # Start Dashboard Frontend (auto-opens in browser; --no-open default overridden)
    # It listens on loopback only: its proxy rewrites Host to the daemon's,
    # so a LAN client reaching it would get past the daemon's Host check.
    # Set PREP_DASHBOARD_HOST (read by vite.config.ts), e.g. 0.0.0.0, to opt
    # in to LAN access; a page loaded that way is read-only (vite.config.ts
    # says why).
    log_info "Starting Dashboard frontend on port $DASHBOARD_PORT..."
    (source ~/.nvm/nvm.sh && nvm use 20 >/dev/null && cd "$PROJECT_ROOT/src/prep/dashboard" && npm run dev -- --port $DASHBOARD_PORT --open) &
    DASHBOARD_PID=$!
    echo ""

    # NOTE: Storybook (private + public preview + public bundle build) is no
    # longer started by dev.sh. Run it manually when needed:
    #   cd packages/ui && npm run storybook   # private, :6006
    #   STORYBOOK_PUBLIC=true npx storybook dev -p 6007   # public preview
    # The kill_port cleanup for the storybook ports is retained below so
    # --kill still tears down any you started by hand.
    echo ""

    # Start Websites (turbo dev runs all apps)
    log_info "Starting websites (marketing, docs, support, payments)..."
    if [ -d "$PROJECT_ROOT/websites/apps" ]; then
        (source ~/.nvm/nvm.sh && nvm use 20 >/dev/null && cd "$PROJECT_ROOT" && NEXT_IGNORE_INCORRECT_LOCKFILE=1 npx turbo run dev --filter="./websites/apps/*") &
        WEBSITES_PID=$!
    else
        log_warn "No websites/apps directory found — skipping website dev servers"
        WEBSITES_PID=""
    fi
    echo ""

    # Wait a moment for services to initialize
    sleep 5

    # Print summary
    echo ""
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║                    Services Running                          ║"
    echo "╠══════════════════════════════════════════════════════════════╣"
    echo "║  Prep Daemon     │  http://localhost:$DAEMON_PORT              ║"
    echo "║  Dashboard UI      │  http://localhost:$DASHBOARD_PORT              ║"
    echo "║  Marketing Site    │  http://localhost:$MARKETING_PORT               ║"
    echo "║  Docs Site         │  http://localhost:$DOCS_PORT               ║"
    echo "║  Support Site      │  http://localhost:$SUPPORT_PORT               ║"
    echo "║  Payments Site     │  http://localhost:$PAYMENTS_PORT               ║"
    echo "╠══════════════════════════════════════════════════════════════╣"
    echo "║  Press Ctrl+C to stop all services                           ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo ""

    # Wait for all background processes
    wait
}

# Parse arguments, only when run: the tests source this file for its
# functions.
[ "${BASH_SOURCE[0]}" = "$0" ] || return 0
case "${1:-}" in
    --kill|kill)
        log_info "Killing all dev services..."
        # Stop the watchdog first so it doesn't immediately respawn the daemon
        pkill -f "daemon_watchdog.sh" 2>/dev/null || true
        kill_port $DAEMON_PORT
        kill_port $DASHBOARD_PORT
        kill_port $STORYBOOK_PORT
        kill_port $STORYBOOK_PUBLIC_PORT
        kill_port $MARKETING_PORT
        kill_port $DOCS_PORT
        kill_port $SUPPORT_PORT
        kill_port $PAYMENTS_PORT
        log_success "Done"
        exit 0
        ;;
    --help|-h)
        echo "Usage: $0 [--kill|--help]"
        echo ""
        echo "  (no args)   Start all development services"
        echo "  --kill      Kill all services on dev ports"
        echo "  --help      Show this help"
        exit 0
        ;;
    *)
        main
        ;;
esac
