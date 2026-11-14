#!/bin/bash
# install_launchagent.sh — register a launchd LaunchAgent that keeps the Prep
# daemon (port 8400) running from login, respawning it on crash.
#
# Why: MCP clients (Claude Desktop via mcp-remote→SSE, Antigravity via stdio
# prep-mcp) only recover from a *mid-session* daemon restart. If the daemon is
# down when the client app starts, mcp-remote's initial connect fails and the
# app never respawns the bridge — only an app restart recovers. A KeepAlive
# agent removes the ordering class entirely: the daemon is up before any app.
#
# Usage:
#   scripts/install_launchagent.sh            # install + load (daemon starts now)
#   scripts/install_launchagent.sh --status   # show agent + daemon state
#   scripts/install_launchagent.sh --unload   # stop the agent (daemon exits)
#
# Idempotent: re-running replaces the plist and reloads the agent.
# The agent itself delegates to scripts/daemon_watchdog.sh, which owns the
# crash-loop guard (5 fast-crash bails) and per-run logs.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="com.magneticanomaly.sourceprep.daemon"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
WATCHDOG="$PROJECT_ROOT/scripts/daemon_watchdog.sh"
LOG_DIR="${PREP_LAUNCHAGENT_LOG_DIR:-$HOME/.local/share/sourceprep/launchagent}"

ACTION="${1:-install}"

# Values captured at install time so the agent survives PATH/shell changes.
PYTHON_BIN="${PREP_LAUNCHAGENT_PYTHON:-$(command -v python3.11 || command -v python3 || true)}"
DAEMON_PORT="${PREP_DAEMON_PORT:-8400}"

if [ ! -x "$WATCHDOG" ]; then
  echo "error: $WATCHDOG not found or not executable" >&2
  exit 1
fi

_plist_loaded() {
  launchctl list 2>/dev/null | awk '{print $3}' | grep -qx "$LABEL"
}

_daemon_running() {
  # launchd's KeepAlive=SuccessfulExit would respawn on graceful exit too;
  # we use KeepAlive=true (always) + the watchdog's own crash-loop guard.
  nc -z 127.0.0.1 "$DAEMON_PORT" >/dev/null 2>&1
}

case "$ACTION" in
  --status)
    if _plist_loaded; then echo "agent: loaded (label $LABEL)"; else echo "agent: NOT loaded"; fi
    if _daemon_running; then echo "daemon: listening on :$DAEMON_PORT"; else echo "daemon: NOT listening on :$DAEMON_PORT"; fi
    launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -E "state|last exit|runs" || true
    ;;

  --unload)
    if _plist_loaded; then
      launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || launchctl remove "$LABEL" 2>/dev/null || true
      echo "agent unloaded (daemon watchdog stopped; a running daemon is left as-is)"
    else
      echo "agent was not loaded"
    fi
    ;;

  install)
    if [ -z "$PYTHON_BIN" ]; then
      echo "error: no python3.11/python3 found on PATH; set PREP_LAUNCHAGENT_PYTHON" >&2
      exit 1
    fi

    mkdir -p "$HOME/Library/LaunchAgents" "$LOG_DIR"

    cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>${WATCHDOG}</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PROJECT_ROOT</key>
    <string>${PROJECT_ROOT}</string>
    <key>DAEMON_PORT</key>
    <string>${DAEMON_PORT}</string>
    <key>LOG_DIR</key>
    <string>${LOG_DIR}</string>
    <key>TOKENIZERS_PARALLELISM</key>
    <string>false</string>
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>${LOG_DIR}/launchagent.log</string>
  <key>StandardErrorPath</key>
  <string>${LOG_DIR}/launchagent.log</string>
  <key>ProcessType</key>
  <string>Background</string>
</dict>
</plist>
EOF

    # Replace any previously loaded copy, then bootstrap the new one.
    if _plist_loaded; then
      launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
    fi
    launchctl bootstrap "gui/$(id -u)" "$PLIST"
    launchctl enable "gui/$(id -u)/$LABEL" 2>/dev/null || true

    # Wait briefly for the watchdog to bring the port up (first boot).
    for _ in $(seq 1 30); do
      if _daemon_running; then
        echo "installed: daemon listening on :$DAEMON_PORT (label $LABEL)"
        exit 0
      fi
      sleep 1
    done
    echo "installed: agent loaded, but port :$DAEMON_PORT not up after 30s — check $LOG_DIR/launchagent.log and history.log" >&2
    exit 1
    ;;
esac
