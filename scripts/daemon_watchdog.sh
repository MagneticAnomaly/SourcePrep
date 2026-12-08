#!/bin/bash
# daemon_watchdog.sh — respawn the Prep daemon if it exits, logging every
# start/exit with timestamp + exit code. Captures stdout+stderr per-run so
# the traceback that killed the previous run is available after the restart.
#
# Usage (from dev.sh or standalone):
#   PROJECT_ROOT=/path/to/Prep DAEMON_PORT=8400 scripts/daemon_watchdog.sh
#
# Stops: Ctrl-C, SIGTERM, or touch /tmp/prep_daemon_stop. Only this script
# reads that file; the launchd agent has its own (/tmp/prep_agent_stop).
#
# The launchd agent (scripts/install_launchagent.sh) may already be serving
# the port. Before each spawn this script waits while another daemon serves,
# holds, or is starting on the port, and takes over when it comes free. The
# checks and the log bounds are shared with the agent in
# daemon_supervisor_lib.sh.

set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="${PROJECT_ROOT:-/Volumes/4TB-BAD/HumanAI/Prep}"
DAEMON_PORT="${DAEMON_PORT:-8400}"
LOG_DIR="${LOG_DIR:-/tmp/prep_daemon_logs}"
STOP_FILE="${PREP_DAEMON_STOP_FILE:-/tmp/prep_daemon_stop}"
HISTORY_LOG="$LOG_DIR/history.log"
SUP_TAG="[watchdog]"
SUP_ECHO=1

# shellcheck source=daemon_supervisor_lib.sh
. "$SCRIPT_DIR/daemon_supervisor_lib.sh" || exit 1

# Prevent huggingface/tokenizers fork-after-parallelism deadlock when
# the daemon spawns subprocesses after tokenizer init. (Standalone
# launches must set this too — dev.sh does the same.)
export TOKENIZERS_PARALLELISM=false
# Do not send ~/.cache/huggingface/token on the metadata HEADs the embedder
# makes at load. Not HF_HUB_OFFLINE, which also breaks the dashboard's
# model-download button. Found 2026-09-22 (Halbert security findings §11).
export HF_HUB_DISABLE_IMPLICIT_TOKEN=1

mkdir -p "$LOG_DIR"
rm -f "$STOP_FILE"

STOP_REQUESTED=0
CHILD_PID=""
# Every exit goes through here, so no poll sleep or prune outlives the script.
quit() {
  sup_stop_helpers
  exit "$1"
}
# CHILD_PID is the daemon itself. Its tee is its own child (the process
# substitution execs tee) and exits once it has written the daemon's last
# lines, the shutdown ones included.
cleanup() {
  STOP_REQUESTED=1
  sup_log "shutting down, killing child PID ${CHILD_PID:-?}"
  if [ -n "$CHILD_PID" ]; then
    kill "$CHILD_PID" 2>/dev/null
  fi
  quit 0
}
# F-81: Trap HUP too (parent dev.sh teardown sends SIGHUP to children)
trap cleanup INT TERM HUP

# Crash-loop guard: if the daemon dies within MIN_UPTIME seconds, we wait
# COOLDOWN before trying again, and bail after MAX_FAST_CRASHES consecutive
# fast crashes so we don't thrash a broken build.
sup_read_crash_settings
fast_crashes=0

sup_log "started pid=$$ port=$DAEMON_PORT log_dir=$LOG_DIR"
sup_prune_run_logs_bg

while true; do
  # Returns at once when the port is free; fails when the stop file appears.
  if ! sup_wait_for_free_port; then
    sup_log "stop file present, exiting"
    rm -f "$STOP_FILE"
    quit 0
  fi
  sup_prune_run_logs_bg

  ts=$(date -u +%Y%m%d_%H%M%S)
  run_log="$LOG_DIR/daemon_${ts}.log"
  started_at=$(date -u +%s)
  sup_log "$(date -u +%Y-%m-%dT%H:%M:%SZ) spawning daemon → $run_log"

  # Tee to both the per-run log and our own stdout for live monitoring,
  # through a process substitution rather than a pipe: $! is then the daemon,
  # not tee, so wait gives the daemon's exit code and the TERM trap stops the
  # daemon while its tee still runs to write the shutdown lines. bash forks
  # the substitution inside the daemon's subshell; `exec tee` keeps it from
  # leaving a copy of this script (which pgrep -f daemon_watchdog.sh lists as
  # a second watchdog) between the daemon and tee.
  # Phase 133: prefer .venv/bin/python over system python3.11. The venv
  # has prep_engine (Rust PyO3 binding) installed via maturin develop;
  # system python3.11 typically does not. After Phase 133, prep_engine
  # is imported by builder.py + coverage.py at module load time, so
  # using the wrong interpreter fast-crashes the daemon.
  if [ -x "$PROJECT_ROOT/.venv/bin/python" ]; then
    DAEMON_PY="$PROJECT_ROOT/.venv/bin/python"
  else
    DAEMON_PY="python3.11"
  fi
  (
    cd "$PROJECT_ROOT"
    PYTHONPATH="$PROJECT_ROOT/src" exec "$DAEMON_PY" -m prep.cli serve --port "$DAEMON_PORT" 2>&1
  ) > >(exec tee "$run_log") &
  CHILD_PID=$!
  sup_spawn_started "$CHILD_PID"

  wait "$CHILD_PID"
  exit_code=$?
  # Cleared so a later TERM, possibly hours into a wait, signals no
  # recycled pid.
  CHILD_PID=""
  ended_at=$(date -u +%s)
  uptime=$((ended_at - started_at))
  # tee writes the daemon's last lines after the daemon has exited. Give it
  # 2-3 s (SECONDS counts whole seconds), so the tail below has them: one ps
  # to find it, then the kill -0 builtin. Twenty passes of a ps each made the
  # wait 7-8 s, and more under load. A child of the daemon that keeps its
  # stdout open keeps tee running past that.
  tee_pid=$(ps -Ao pid=,args= 2>/dev/null | awk -v a="tee $run_log" '
    { line = $0; sub(/^ *[0-9]+ /, "", line); if (line == a) { print $1; exit } }')
  tee_until=$((SECONDS + 3))
  while [ -n "$tee_pid" ] && [ "$SECONDS" -lt "$tee_until" ] && kill -0 "$tee_pid" 2>/dev/null; do
    sleep 0.1
  done

  # If cleanup was triggered or stop file appeared while we were waiting,
  # don't respawn — exit cleanly.
  if [ "$STOP_REQUESTED" -eq 1 ] || [ -f "$STOP_FILE" ]; then
    sup_log "stop requested, not respawning"
    rm -f "$STOP_FILE"
    quit 0
  fi

  tail_n=40
  tail_summary=$(tail -n "$tail_n" "$run_log" 2>/dev/null | sed 's/^/    /')

  {
    echo "[watchdog] $(date -u +%Y-%m-%dT%H:%M:%SZ) daemon exited code=$exit_code uptime=${uptime}s"
    echo "[watchdog] last ${tail_n} lines of $run_log:"
    printf '%s\n' "$tail_summary"
    echo "[watchdog] -----"
  } | tee -a "$HISTORY_LOG"

  if [ "$uptime" -lt "$MIN_UPTIME" ]; then
    fast_crashes=$((fast_crashes + 1))
    sup_log "fast crash #$fast_crashes (uptime=${uptime}s < ${MIN_UPTIME}s)"
    if [ "$fast_crashes" -ge "$MAX_FAST_CRASHES" ]; then
      sup_log "$MAX_FAST_CRASHES fast crashes in a row — stopping to avoid thrash. Fix the issue and restart manually."
      quit 1
    fi
    sup_sleep "$COOLDOWN"
  else
    fast_crashes=0
    sup_sleep 1
  fi
done
