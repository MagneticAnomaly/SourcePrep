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

# F-81: Ensure the daemon watchdog and all dev-server children die when
# dev.sh exits (Ctrl-C, SIGTERM, normal exit). Without this the watchdog
# survives the script teardown and keeps respawning the daemon.
cleanup_all() {
    # Disable the trap so we don't recurse
    trap - EXIT INT TERM HUP
    log_info "Shutting down all services..."
    # Tell watchdog to stop gracefully (so it doesn't re-spawn daemon)
    touch /tmp/prep_daemon_stop 2>/dev/null || true
    pkill -f "daemon_watchdog.sh" 2>/dev/null || true
    # Kill processes on known dev ports
    kill_port $DAEMON_PORT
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
trap cleanup_all EXIT INT TERM HUP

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

# Kill process on a specific port if it exists
kill_port() {
    local port=$1
    local pid=$(lsof -ti :$port 2>/dev/null || true)
    if [ -n "$pid" ]; then
        log_warn "Port $port in use by PID $pid - killing..."
        kill -9 $pid 2>/dev/null || true
        sleep 0.5
        log_success "Port $port freed"
    fi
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

    cd "$PROJECT_ROOT"

    # Kill any existing processes on our ports
    log_info "Cleaning up ports..."
    kill_port $DAEMON_PORT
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
    # Kill orphaned prep processes that may not be listening on a port.
    # MCP processes hold SQLite connections to prep_settings.db — if they
    # have uncommitted transactions, the daemon can't write to the DB.
    pkill -f "prep.cli serve" 2>/dev/null || true
    pkill -f "prep serve" 2>/dev/null || true
    pkill -f "prep mcp" 2>/dev/null || true
    pkill -f "daemon_watchdog.sh" 2>/dev/null || true
    sleep 1
    # F-81: Launch under a watchdog so crash tracebacks are captured
    # (/tmp/prep_daemon_logs/daemon_<ts>.log) and the daemon respawns
    # automatically. history.log records every spawn/exit with exit code
    # + last 40 lines of that run's log so you can see WHY it died.
    # Bails after 5 consecutive fast crashes (<30s uptime) to avoid thrash.
    # If the launchagent (scripts/install_launchagent.sh) is loaded too, it
    # respawns the daemon killed above, and whichever daemon binds first
    # serves: the other supervisor waits and takes over when it goes away.
    if launchctl list 2>/dev/null | awk '{print $3}' | grep -qx "com.magneticanomaly.sourceprep.daemon"; then
        log_warn "The SourcePrep launchagent is loaded and also supervises :$DAEMON_PORT; whichever daemon binds first serves and the other waits. To have this watchdog's daemon serve: scripts/install_launchagent.sh --unload"
    fi
    PROJECT_ROOT="$PROJECT_ROOT" DAEMON_PORT="$DAEMON_PORT" \
      "$PROJECT_ROOT/scripts/daemon_watchdog.sh" &
    DAEMON_PID=$!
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

# Parse arguments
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
