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
# macOS 27 wrinkle (verified 2026-11-14): launchd-spawned children get
# "Operation not permitted" reading *script* files on external volumes
# (/Volumes/*), but CAN execute binaries there (venv python runs). So the
# agent runs launchagent_bootstrap.sh copied to the internal disk
# (~/.local/share/sourceprep/launchagent/), which contains the watchdog logic
# inline and execs the venv python directly. daemon_supervisor_lib.sh, which
# it sources, is copied next to it for the same reason.
#
# The agent and dev.sh's watchdog can both be running. Each waits while the
# other's daemon serves the port and takes over when it comes free, so
# installing this while dev.sh runs is safe: the agent starts out waiting.
#
# Usage:
#   scripts/install_launchagent.sh            # install + load (daemon starts now)
#   scripts/install_launchagent.sh --status   # show agent + daemon state
#   scripts/install_launchagent.sh --unload   # stop the agent; its daemon stops too
#   scripts/install_launchagent.sh --print-plist  # print the plist, install nothing
#
# Env overrides (captured into the plist at install time):
#   PREP_PROJECT_ROOT   project root            (default: this script's repo)
#   PREP_DAEMON_PORT    port                     (default: 8400)
#   PREP_PYTHON_BIN     venv python to exec      (default: <root>/.venv/bin/python)
#   PREP_DEV_ORIGINS    extra browser origins    (kept, then extended with the
#                       dashboard and Storybook dev origins from dev_origins.sh)
#   PREP_AGENT_LOG_DIR  run logs + history.log   (default: the agent's folder)
#   PREP_AGENT_STOP_FILE, PREP_SUPERVISOR_POLL_SEC,
#   PREP_SUPERVISOR_STARTING_GRACE_SEC, PREP_SUPERVISOR_HEALTH_TIMEOUT_SEC,
#   PREP_SUPERVISOR_KEEP_RUN_LOGS, PREP_SUPERVISOR_HISTORY_MAX_KB,
#   PREP_SUPERVISOR_MIN_UPTIME_SEC, PREP_SUPERVISOR_CRASH_COOLDOWN_SEC,
#   PREP_SUPERVISOR_CRASH_PAUSE_SEC
#                       written into the plist only when set here; the agent
#                       reads no other environment, so one set only in your
#                       shell reaches dev.sh's watchdog and not the agent.
#                       Not PREP_SUPERVISOR_SPAWN_LOCK: both supervisors must
#                       use the same lock, so it stays at its default here.
#
# The daemon refuses writes and CORS reads from browser origins it does not
# know (src/prep/api/security.py). The dashboard dev server run on its own
# (`cd src/prep/dashboard && npm run dev`) proxies to this agent's daemon, so
# the plist carries the same PREP_DEV_ORIGINS that dev.sh exports. An agent
# installed before that needs this script re-run to pick it up.
#
# Idempotent: re-running replaces the bootstrap + plist and reloads the agent.
# The new plist is written in the agent's folder and checked with plutil
# before the loaded agent is booted out, so a plist that would not load leaves
# the old agent running and nothing new in ~/Library/LaunchAgents. Each
# install moves the previous launchagent.log (launchd's stdout and stderr for
# the agent) to launchagent.log.1.
#
# ProcessType is Standard, the same class as no ProcessType (launchd's
# "daemon" spawn type, PRI 20 here). Background ran the agent and every
# process it starts at PRI 4 with throttled I/O: under load each lsof or ps
# check took 12-41 s instead of under 1 s, a takeover took 398 s instead of
# 16 s, and the daemon it started served every MCP call at that priority.
# ExitTimeOut is the time launchd gives the agent between its TERM and a
# SIGKILL (5 s by default here). bash runs the TERM trap only once the command
# it is in returns, and an lsof or ps can take a few seconds under load.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=dev_origins.sh
source "$SCRIPT_DIR/dev_origins.sh"
PROJECT_ROOT="${PREP_PROJECT_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
LABEL="com.magneticanomaly.sourceprep.daemon"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
BOOTSTRAP_SRC="$SCRIPT_DIR/launchagent_bootstrap.sh"
AGENT_DIR="$HOME/.local/share/sourceprep/launchagent"
BOOTSTRAP_DST="$AGENT_DIR/launchagent_bootstrap.sh"
LIB_SRC="$SCRIPT_DIR/daemon_supervisor_lib.sh"
LIB_DST="$AGENT_DIR/daemon_supervisor_lib.sh"
LOG_DIR="${PREP_AGENT_LOG_DIR:-$AGENT_DIR}"
DAEMON_PORT="${PREP_DAEMON_PORT:-8400}"
PYTHON_BIN="${PREP_PYTHON_BIN:-$PROJECT_ROOT/.venv/bin/python}"
DEV_ORIGINS="${PREP_DEV_ORIGINS:+$PREP_DEV_ORIGINS,}$(prep_dev_origins)"
# Seconds launchd waits after the agent's TERM before it SIGKILLs it.
EXIT_TIMEOUT=20
# The new plist is written here, outside ~/Library/LaunchAgents, until it has
# passed plutil: a leftover in the agent's folder is not a second agent.
STAGED_PLIST="$AGENT_DIR/${LABEL}.plist.new"

ACTION="${1:-install}"

for src in "$BOOTSTRAP_SRC" "$LIB_SRC"; do
  if [ ! -f "$src" ]; then
    echo "error: $src not found" >&2
    exit 1
  fi
done

# awk reads all of launchctl's output: grep -q would stop at the first match,
# and under pipefail the SIGPIPE that awk got made this report "not loaded".
_plist_loaded() {
  launchctl list 2>/dev/null | awk -v l="$LABEL" '$3 == l { f = 1 } END { exit !f }'
}

# Escape a value for the plist: a path with & or < in it breaks the XML.
_xml() {
  printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'
}

# The supervisor settings set when this script runs, as plist entries.
_supervisor_env() {
  local name
  for name in PREP_AGENT_STOP_FILE PREP_SUPERVISOR_POLL_SEC \
    PREP_SUPERVISOR_STARTING_GRACE_SEC PREP_SUPERVISOR_HEALTH_TIMEOUT_SEC \
    PREP_SUPERVISOR_KEEP_RUN_LOGS PREP_SUPERVISOR_HISTORY_MAX_KB \
    PREP_SUPERVISOR_MIN_UPTIME_SEC PREP_SUPERVISOR_CRASH_COOLDOWN_SEC \
    PREP_SUPERVISOR_CRASH_PAUSE_SEC; do
    if [ -n "${!name:-}" ]; then
      printf '    <key>%s</key>\n    <string>%s</string>\n' "$name" "$(_xml "${!name}")"
    fi
  done
}

_daemon_running() {
  nc -z 127.0.0.1 "$DAEMON_PORT" >/dev/null 2>&1
}

_render_plist() {
  cat <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>$(_xml "$BOOTSTRAP_DST")</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PREP_PROJECT_ROOT</key>
    <string>$(_xml "$PROJECT_ROOT")</string>
    <key>PREP_DAEMON_PORT</key>
    <string>$(_xml "$DAEMON_PORT")</string>
    <key>PREP_PYTHON_BIN</key>
    <string>$(_xml "$PYTHON_BIN")</string>
    <key>PREP_AGENT_LOG_DIR</key>
    <string>$(_xml "$LOG_DIR")</string>
    <key>PREP_DEV_ORIGINS</key>
    <string>$(_xml "$DEV_ORIGINS")</string>
$(_supervisor_env)
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>$(_xml "$LOG_DIR/launchagent.log")</string>
  <key>StandardErrorPath</key>
  <string>$(_xml "$LOG_DIR/launchagent.log")</string>
  <key>ProcessType</key>
  <string>Standard</string>
  <key>ExitTimeOut</key>
  <integer>${EXIT_TIMEOUT}</integer>
</dict>
</plist>
EOF
}

case "$ACTION" in
  --print-plist)
    _render_plist
    ;;

  --status)
    if _plist_loaded; then echo "agent: loaded (label $LABEL)"; else echo "agent: NOT loaded"; fi
    if _daemon_running; then echo "daemon: listening on :$DAEMON_PORT"; else echo "daemon: NOT listening on :$DAEMON_PORT"; fi
    launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -E "state =|last exit|runs =" || true
    ;;

  --unload)
    if _plist_loaded; then
      launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || launchctl remove "$LABEL" 2>/dev/null || true
      # The agent's TERM trap stops the daemon it started. A daemon still on
      # the port afterwards is someone else's, most likely dev.sh's.
      echo "agent unloaded; a daemon it started stops with it."
      echo "If dev.sh's watchdog is running, its daemon keeps serving :$DAEMON_PORT, or the watchdog starts one within about 20 s. Leave the :$DAEMON_PORT listener alone."
    else
      echo "agent was not loaded"
    fi
    ;;

  install)
    if [ ! -x "$PYTHON_BIN" ]; then
      echo "error: python at $PYTHON_BIN not executable; set PREP_PYTHON_BIN" >&2
      exit 1
    fi

    mkdir -p "$AGENT_DIR" "$HOME/Library/LaunchAgents"
    # Whatever stops this install before the renames below leaves no staged
    # copy behind, except a plist that failed plutil, kept to be looked at.
    keep_staged=0
    trap 'rm -f "$BOOTSTRAP_DST.new" "$LIB_DST.new"; [ "$keep_staged" = 1 ] || rm -f "$STAGED_PLIST"' EXIT
    _render_plist > "$STAGED_PLIST"
    if command -v plutil >/dev/null 2>&1 && ! plutil -lint -s "$STAGED_PLIST" >&2; then
      keep_staged=1
      echo "error: the new plist ($STAGED_PLIST) is not valid; any loaded agent was left alone" >&2
      exit 1
    fi

    # Copy the bootstrap to the internal disk: launchd can read it there.
    # (External-volume scripts are unreadable to launchd children — see header.)
    # Each copy goes in under a new name and is renamed over the old one, so
    # the running agent's bash, which reads its script as it goes, keeps
    # reading the old file until it is booted out.
    cp "$BOOTSTRAP_SRC" "$BOOTSTRAP_DST.new"
    chmod +x "$BOOTSTRAP_DST.new"
    mv -f "$BOOTSTRAP_DST.new" "$BOOTSTRAP_DST"
    cp "$LIB_SRC" "$LIB_DST.new"
    mv -f "$LIB_DST.new" "$LIB_DST"
    mv -f "$STAGED_PLIST" "$PLIST"

    # Replace any previously loaded copy, then bootstrap the new one.
    if _plist_loaded; then
      launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
    fi
    # One generation of launchd's log for the agent: this install's output
    # starts a new file, and nothing else ever trims it.
    if [ -f "$LOG_DIR/launchagent.log" ]; then
      mv -f "$LOG_DIR/launchagent.log" "$LOG_DIR/launchagent.log.1"
    fi
    launchctl bootstrap "gui/$(id -u)" "$PLIST"
    launchctl enable "gui/$(id -u)/$LABEL" 2>/dev/null || true

    # Wait for the port to come up. A first start runs the daemon's whole
    # startup (10-40 s) before it binds. If a daemon was already running
    # outside launchd (dev.sh's watchdog), the agent waits instead of
    # spawning and takes over when that daemon goes away; its history.log
    # says which. The port is up either way.
    for _ in $(seq 1 90); do
      if _daemon_running; then
        echo "installed: daemon listening on :$DAEMON_PORT (label $LABEL)"
        echo "bootstrap: $BOOTSTRAP_DST"
        exit 0
      fi
      sleep 1
    done
    echo "installed: agent loaded, but port :$DAEMON_PORT not up after 90s" >&2
    echo "check: $LOG_DIR/launchagent.log and history.log; also stop any manually-started daemon" >&2
    exit 1
    ;;
esac
