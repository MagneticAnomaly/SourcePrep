#!/bin/bash
# daemon_supervisor_lib.sh: what the daemon's two supervisors check before
# they start a daemon, and the bounds on their logs.
#
# Sourced, not run, by scripts/daemon_watchdog.sh (dev.sh's supervisor) and
# by scripts/launchagent_bootstrap.sh (the launchd agent's). The agent sources
# the copy that install_launchagent.sh puts next to it on the internal disk,
# because launchd children cannot read scripts on /Volumes. Keep this file
# bash 3.2 compatible: the agent runs under macOS /bin/bash.
#
# Why it exists: each supervisor used to start a daemon whenever its own
# child was gone. With both running, the one that lost the race for :8400
# started a fresh daemon every 10-40 s, and each of those ran the whole
# FastAPI startup before exiting on "[Errno 48] address already in use".
# Between 2026-11-19 and 2026-11-27 that left 44,628 run logs and a 236 MB
# history.log in the agent's folder. Now a supervisor looks first and waits
# while another daemon serves the port, holds it, or is starting up to bind
# it, and takes over when the port comes free.
#
# The caller sets these before calling anything here:
#   SUP_TAG       prefix for its log lines, e.g. "[agent]"
#   SUP_ECHO      1 to print log lines on stdout as well (dev.sh's terminal)
#   DAEMON_PORT   the daemon's port
#   LOG_DIR       where the daemon_<ts>.log run logs go
#   HISTORY_LOG   the supervisor's own log
#   STOP_FILE     the supervisor stops when this file appears
#
# Tunables, read from the environment:
#   PREP_SUPERVISOR_POLL_SEC            (10)   re-check interval while waiting
#   PREP_SUPERVISOR_STARTING_GRACE_SEC  (120)  how long to wait for a daemon
#                                              that is running but has not
#                                              bound the port yet
#   PREP_SUPERVISOR_HEALTH_TIMEOUT_SEC  (3)    timeout for GET /health
#   PREP_SUPERVISOR_KEEP_RUN_LOGS       (20)   run logs kept, the next run's
#                                              included
#   PREP_SUPERVISOR_HISTORY_MAX_KB      (5120) past this, history.log is cut
#                                              to its newest half

# Print $1 if it is a whole number, else the default $2.
_sup_int() {
  case "${1:-}" in
    '' | *[!0-9]*) printf '%s\n' "$2" ;;
    *) printf '%s\n' "$1" ;;
  esac
}

_sup_now() { date -u +%Y-%m-%dT%H:%M:%SZ; }

# Cut HISTORY_LOG to its newest half once it passes the cap. The run logs
# hold the detail; history.log only needs the recent spawns and exits.
sup_cap_history() {
  local max_kb max_bytes size keep tmp
  [ -f "$HISTORY_LOG" ] || return 0
  max_kb=$(_sup_int "${PREP_SUPERVISOR_HISTORY_MAX_KB:-}" 5120)
  [ "$max_kb" -ge 1 ] || max_kb=1
  max_bytes=$((max_kb * 1024))
  size=$(wc -c <"$HISTORY_LOG" | tr -d ' ')
  [ "${size:-0}" -gt "$max_bytes" ] || return 0
  keep=$((max_bytes / 2))
  tmp="$HISTORY_LOG.trim.$$"
  {
    printf '%s %s history.log passed %s KB; kept its newest %s KB\n' \
      "$SUP_TAG" "$(_sup_now)" "$max_kb" "$((keep / 1024))"
    # The cut lands mid-line, so drop the first, partial line.
    tail -c "$keep" "$HISTORY_LOG" | tail -n +2
  } >"$tmp" && mv -f "$tmp" "$HISTORY_LOG" || rm -f "$tmp"
}

# Append one line to HISTORY_LOG, and to stdout when SUP_ECHO=1.
sup_log() {
  sup_cap_history
  if [ "${SUP_ECHO:-0}" = 1 ]; then
    printf '%s %s\n' "$SUP_TAG" "$*" | tee -a "$HISTORY_LOG"
  else
    printf '%s %s\n' "$SUP_TAG" "$*" >>"$HISTORY_LOG"
  fi
}

# Delete all but the newest KEEP-1 run logs, leaving room for the next run's.
# find, not a glob handed to ls or rm: 44,000 paths overflow ARG_MAX. The
# names sort by time (daemon_YYYYMMDD_HHMMSS.log).
sup_prune_run_logs() {
  local keep old n
  keep=$(_sup_int "${PREP_SUPERVISOR_KEEP_RUN_LOGS:-}" 20)
  [ "$keep" -ge 1 ] || keep=1
  old=$(find "$LOG_DIR" -maxdepth 1 -type f -name 'daemon_*.log' 2>/dev/null |
    sort -r | tail -n +"$keep")
  [ -n "$old" ] || return 0
  n=$(printf '%s\n' "$old" | wc -l | tr -d ' ')
  printf '%s\n' "$old" | tr '\n' '\0' | xargs -0 rm -f
  sup_log "$(_sup_now) removed $n old run log(s); keeping at most $keep"
}

# Succeed when something accepts TCP connections on 127.0.0.1:DAEMON_PORT.
# A bare connect sends no request, so the serving daemon logs nothing for it.
sup_port_listening() {
  (exec 3<>"/dev/tcp/127.0.0.1/$DAEMON_PORT") 2>/dev/null
}

# Succeed when GET /health answers 200, i.e. the holder is a working daemon.
sup_daemon_healthy() {
  local timeout code
  command -v curl >/dev/null 2>&1 || return 1
  timeout=$(_sup_int "${PREP_SUPERVISOR_HEALTH_TIMEOUT_SEC:-}" 3)
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time "$timeout" \
    "http://127.0.0.1:$DAEMON_PORT/health" 2>/dev/null)
  [ "$code" = 200 ]
}

# Print the pid listening on DAEMON_PORT, or "?" when lsof cannot say.
sup_listener_pid() {
  local pid
  pid=$(lsof -nP -t -iTCP:"$DAEMON_PORT" -sTCP:LISTEN 2>/dev/null | head -n 1)
  printf '%s\n' "${pid:-?}"
}

# Print the pid of a daemon process for DAEMON_PORT, matching the command
# line both supervisors start (python -m prep.cli serve --port N), and fail
# when there is none. Called only between spawns, so it never finds this
# supervisor's own daemon.
sup_daemon_pid() {
  local pid
  pid=$(pgrep -f "prep[.]cli serve --port $DAEMON_PORT( |\$)" 2>/dev/null | head -n 1)
  [ -n "$pid" ] && printf '%s\n' "$pid"
}

# Call before starting a daemon. Blocks while another daemon serves
# DAEMON_PORT, while something else holds it (a new daemon could not bind),
# or while a daemon process is starting up to bind it. Returns 0 when the
# caller should start a daemon and 1 when STOP_FILE appeared.
#
# A free port starts a daemon at once only on the first check. After a wait
# the port must be free on two checks in a row: the other supervisor
# restarts its own daemon after a 1-5 s pause, and taking the port inside
# that pause would only swap owners.
#
# Logs once per change of state, not once per check.
sup_wait_for_free_port() {
  local poll grace state prev="" pid="" now since=0 began=0
  poll=$(_sup_int "${PREP_SUPERVISOR_POLL_SEC:-}" 10)
  [ "$poll" -ge 1 ] || poll=1
  grace=$(_sup_int "${PREP_SUPERVISOR_STARTING_GRACE_SEC:-}" 120)
  while :; do
    if [ -f "$STOP_FILE" ]; then
      return 1
    fi
    now=$(date +%s)
    if sup_port_listening; then
      state=held
    elif pid=$(sup_daemon_pid); then
      state=starting
    else
      state=free
    fi

    case "$state" in
      free)
        if [ -z "$prev" ]; then
          return 0
        fi
        if [ "$prev" = free ]; then
          sup_log "$(_sup_now) :$DAEMON_PORT is free after $((now - began))s of waiting; starting a daemon"
          return 0
        fi
        ;;
      held)
        if [ "$prev" != held ]; then
          pid=$(sup_listener_pid)
          if sup_daemon_healthy; then
            sup_log "$(_sup_now) :$DAEMON_PORT is served by a healthy daemon (pid $pid) that this supervisor did not start; not starting another, re-checking every ${poll}s"
          else
            sup_log "$(_sup_now) :$DAEMON_PORT is held by pid $pid, which does not answer /health; a new daemon could not bind, re-checking every ${poll}s"
          fi
        fi
        ;;
      starting)
        if [ "$prev" != starting ]; then
          since=$now
          sup_log "$(_sup_now) a daemon for :$DAEMON_PORT is starting (pid $pid); waiting up to ${grace}s for it to bind"
        elif [ $((now - since)) -ge "$grace" ]; then
          sup_log "$(_sup_now) pid $pid has not bound :$DAEMON_PORT in ${grace}s; starting a daemon anyway"
          return 0
        fi
        ;;
    esac

    if [ -z "$prev" ]; then
      began=$now
    fi
    prev=$state
    # wait, not a foreground sleep: a TERM trap runs as soon as the signal
    # arrives instead of after the sleep (launchd SIGKILLs after 20 s).
    sleep "$poll" &
    wait $! 2>/dev/null
  done
}
