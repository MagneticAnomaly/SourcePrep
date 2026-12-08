#!/bin/bash
# Prep Troubleshooting Harness
# =================================
# Strict daemon-only environment for isolating runtime bugs.
# Unlike scripts/dev.sh, this:
#   - Starts ONLY the daemon (no dashboard, no storybook, no websites)
#   - No frontend polling storm
#   - Daemon log goes to a known file with timestamps
#   - Provides --status, --kill, --logs subcommands
#
# Usage:
#   scripts/troubleshoot.sh up        Start the daemon (kills first)
#   scripts/troubleshoot.sh down      Kill the daemon and clean up
#   scripts/troubleshoot.sh status    Show daemon state, ports, log path
#   scripts/troubleshoot.sh logs      Tail the daemon log (Ctrl-C to stop)
#   scripts/troubleshoot.sh restart   Equivalent to down + up
#   scripts/troubleshoot.sh dump      py-spy dump of the daemon's threads
#
# Why a separate script: scripts/dev.sh starts the full dashboard stack
# which polls the daemon endpoints aggressively. When investigating runtime
# bugs (F-11 thread pool exhaustion, F-35 swarm hang, AIMD recovery), the
# polling storm pollutes the daemon state and makes diagnosis harder. This
# harness gives a clean baseline.

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

DAEMON_PORT=8400
DAEMON_LOG="/tmp/prep_troubleshoot.log"
DAEMON_PID_FILE="/tmp/prep_troubleshoot.pid"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
DIM='\033[2m'
NC='\033[0m'

log_info() { echo -e "${CYAN}[INFO]${NC} $1"; }
log_ok()   { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_err()  { echo -e "${RED}[ERROR]${NC} $1"; }

# The supervisors' daemon matcher (_sup_daemon_pids_from_ps).
# shellcheck source=daemon_supervisor_lib.sh
. "$SCRIPT_DIR/daemon_supervisor_lib.sh"

# Kill the daemon port's listener, then any daemon process for this port that
# has not bound it (yet): one started as prep.cli serve, prep serve, -m
# prep.server, uvicorn or the app's prep-daemon, matched on its program and
# arguments as the supervisors match it. Listeners only: `lsof -i :PORT` also
# lists every client connected to the port (the mcp-remote bridges of
# Claude's apps, which the apps never start again, and the dashboard's vite
# proxy). Not by pattern either: pkill -f "prep serve" reached the daemons of
# every port, other worktrees' too, and pkill -f "prep mcp" the stdio MCP
# servers of every running IDE, which their apps do not start again.
#
# SIGKILL goes only to the listener and to this harness's own daemon (its
# pid file). Any other process the matcher finds gets a TERM, logged: a
# command line is only a guess at what a process is, and one guess, a lint
# run of src/prep/server.py, was SIGKILLed before the matcher was fixed.
kill_daemon() {
    local pid own others="" alive="" p i
    pid=$(lsof -nP -t -iTCP:"$DAEMON_PORT" -sTCP:LISTEN 2>/dev/null | tr '\n' ' ' || true)
    if [ -n "$pid" ]; then
        log_warn "Port $DAEMON_PORT in use by PID $pid - killing..."
        kill -9 $pid 2>/dev/null || true
        sleep 0.5
    fi
    own=$(cat "$DAEMON_PID_FILE" 2>/dev/null || true)
    pid=$(ps -Aww -o pid=,args= 2>/dev/null | _sup_daemon_pids_from_ps | tr '\n' ' ' || true)
    for p in $pid; do
        if [ "$p" = "$own" ]; then
            log_warn "This harness's daemon, PID $p, has not bound :$DAEMON_PORT - killing..."
            kill -9 "$p" 2>/dev/null || true
        else
            others="$others $p"
        fi
    done
    if [ -n "$others" ]; then
        log_warn "Daemon process for :$DAEMON_PORT not on the port, PID$others - sending TERM..."
        kill $others 2>/dev/null || true
        # uvicorn's graceful shutdown takes up to PREP_SHUTDOWN_GRACE_SEC (5 s).
        for i in $(seq 1 20); do
            alive=""
            for p in $others; do
                if kill -0 "$p" 2>/dev/null; then alive="$alive $p"; fi
            done
            if [ -z "$alive" ]; then break; fi
            sleep 0.5
        done
        if [ -n "$alive" ]; then
            log_warn "Still running 10s after TERM, PID$alive - left alone; check what it is"
        fi
    fi
    rm -f "$DAEMON_PID_FILE"
    if [ -z "$alive" ]; then
        log_ok "Daemon killed"
    fi
}

start_daemon() {
    log_info "Starting Prep daemon (troubleshooting mode)..."
    log_info "  Port: $DAEMON_PORT"
    log_info "  Log:  $DAEMON_LOG"
    log_info "  Mode: daemon ONLY — no dashboard, no storybook, no websites"
    : > "$DAEMON_LOG"

    PYTHONPATH="$PROJECT_ROOT/src" \
        "$PROJECT_ROOT/.venv/bin/python" -m prep.cli serve --port $DAEMON_PORT \
        > "$DAEMON_LOG" 2>&1 &
    local pid=$!
    echo "$pid" > "$DAEMON_PID_FILE"

    # Wait for /health to respond
    local i=0
    for i in $(seq 1 40); do
        if curl -s -m 1 "http://localhost:$DAEMON_PORT/health" >/dev/null 2>&1; then
            log_ok "Daemon ready (PID $pid) after ${i}/2s"
            return 0
        fi
        sleep 0.5
    done
    log_err "Daemon failed to come up in 20s"
    log_err "Last 20 log lines:"
    tail -20 "$DAEMON_LOG" 2>/dev/null || true
    return 1
}

show_status() {
    echo
    echo "═══ Troubleshooting Harness Status ═══"
    if [ -f "$DAEMON_PID_FILE" ]; then
        local pid=$(cat "$DAEMON_PID_FILE")
        if kill -0 $pid 2>/dev/null; then
            log_ok "Daemon: RUNNING (PID $pid)"
            ps -p $pid -o pid,etime,%cpu,%mem,state,command 2>/dev/null | tail -1
        else
            log_warn "Daemon: PID file exists but process is dead"
        fi
    else
        log_warn "Daemon: NO PID file (not started by this harness)"
    fi
    echo
    echo "Listening on port $DAEMON_PORT:"
    lsof -i :$DAEMON_PORT 2>/dev/null | head -5 || echo "  (nothing)"
    echo
    echo "Log file: $DAEMON_LOG"
    if [ -f "$DAEMON_LOG" ]; then
        echo "  Size: $(wc -c < "$DAEMON_LOG") bytes"
        echo "  Last modified: $(stat -f "%Sm" "$DAEMON_LOG")"
    fi
    echo
    echo "Established TCP connections to daemon:"
    local conn_count
    conn_count=$(lsof -i :$DAEMON_PORT 2>/dev/null | grep -c ESTABLISHED || true)
    echo "  $conn_count"
    echo
    # Quick health probe
    echo "Health probe:"
    local health
    health=$(curl -s -m 3 "http://localhost:$DAEMON_PORT/health" 2>&1 || echo "TIMEOUT")
    echo "  /health: $health"
    echo
}

case "${1:-}" in
    up|start)
        kill_daemon
        start_daemon
        show_status
        ;;
    down|stop|kill)
        kill_daemon
        ;;
    restart)
        kill_daemon
        start_daemon
        show_status
        ;;
    status)
        show_status
        ;;
    logs|tail)
        if [ ! -f "$DAEMON_LOG" ]; then
            log_err "No daemon log at $DAEMON_LOG"
            exit 1
        fi
        log_info "Tailing $DAEMON_LOG (Ctrl-C to stop)"
        tail -f "$DAEMON_LOG"
        ;;
    dump)
        if [ ! -f "$DAEMON_PID_FILE" ]; then
            log_err "No daemon PID file"
            exit 1
        fi
        local pid=$(cat "$DAEMON_PID_FILE")
        if ! kill -0 $pid 2>/dev/null; then
            log_err "Daemon process $pid is dead"
            exit 1
        fi
        log_info "py-spy dump of PID $pid:"
        if command -v sudo >/dev/null && [ -n "$TROUBLESHOOT_USE_SUDO" ]; then
            sudo "$PROJECT_ROOT/.venv/bin/py-spy" dump --pid $pid
        else
            "$PROJECT_ROOT/.venv/bin/py-spy" dump --pid $pid 2>&1 || \
                log_warn "py-spy needs sudo on macOS — re-run with TROUBLESHOOT_USE_SUDO=1"
        fi
        ;;
    *)
        cat <<EOF
Prep Troubleshooting Harness

Usage: $0 <command>

Commands:
  up | start    Start the daemon (kills first)
  down | stop   Kill the daemon and clean up
  restart       Equivalent to down + up
  status        Show daemon state, ports, log info
  logs | tail   Tail the daemon log (Ctrl-C to stop)
  dump          py-spy dump of daemon threads (needs sudo on macOS)

Daemon port: $DAEMON_PORT
Log file:    $DAEMON_LOG
PID file:    $DAEMON_PID_FILE

Why this exists: scripts/dev.sh starts the full dashboard stack which
hammers the daemon with polling. This harness runs the daemon in
isolation so runtime bugs (thread pool, swarm hangs, AIMD recovery)
can be diagnosed without polling-storm noise.
EOF
        exit 0
        ;;
esac
