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
#   PREP_SUPERVISOR_SPAWN_LOCK          (/tmp/prep_daemon_<port>.spawnlock)
#                                              the lock both supervisors take
#                                              to start a daemon
#
# Give each supervisor its own LOG_DIR; the defaults differ. Two that share
# one never delete each other's live run log, because pruning skips any log
# a process still has open, but both trim the same history.log and can lose
# a few of each other's lines when they do.

# Print $1 if it is a plain decimal number, else the default $2. A leading
# zero is refused (bash reads 08 as a bad octal number and 010 as 8), and so
# is anything of ten or more digits, which 64-bit arithmetic can overflow.
_sup_int() {
  case "${1:-}" in
    '' | *[!0-9]* | 0?* | ??????????*) printf '%s\n' "$2" ;;
    *) printf '%s\n' "$1" ;;
  esac
}

_sup_now() { date -u +%Y-%m-%dT%H:%M:%SZ; }

# Sleep $1 seconds so that a TERM trap can cut it short. bash runs a trap only
# between commands, and a foreground sleep is one command (launchd SIGKILLs
# 20 s after its TERM). The pid lets the trap kill the sleep too, through
# sup_stop_helpers, instead of leaving it behind.
sup_sleep() {
  sleep "$1" &
  SUP_SLEEP_PID=$!
  wait "$SUP_SLEEP_PID" 2>/dev/null
  SUP_SLEEP_PID=""
}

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

# Append one line to HISTORY_LOG, and to stdout when SUP_ECHO=1. Does not
# trim, so it is safe from a background job; see sup_log.
_sup_write() {
  if [ "${SUP_ECHO:-0}" = 1 ]; then
    printf '%s %s\n' "$SUP_TAG" "$*" | tee -a "$HISTORY_LOG"
  else
    printf '%s %s\n' "$SUP_TAG" "$*" >>"$HISTORY_LOG"
  fi
}

# Trim HISTORY_LOG if it is over the cap, then append one line. Only the
# supervisor's own shell calls this, so only it ever trims.
sup_log() {
  sup_cap_history
  _sup_write "$@"
}

# Delete all but the newest KEEP-1 run logs, leaving room for the next run's.
# Never deletes a run log that a process still has open (another
# supervisor's daemon, when two share LOG_DIR) or one named after this prune
# began (a daemon started while it ran in the background).
#
# find, not a glob handed to ls or rm: 44,000 paths overflow ARG_MAX. -H
# follows LOG_DIR itself when it is a symlink. The names sort by time
# (daemon_YYYYMMDD_HHMMSS.log). Logs through _sup_write, not sup_log: this
# runs in the background, and a trim racing the supervisor's own could drop
# lines.
sup_prune_run_logs() {
  local keep cutoff all open old n
  keep=$(_sup_int "${PREP_SUPERVISOR_KEEP_RUN_LOGS:-}" 20)
  [ "$keep" -ge 1 ] || keep=1
  cutoff="daemon_$(date -u +%Y%m%d_%H%M%S).log"
  all=$(find -H "$LOG_DIR" -maxdepth 1 -type f -name 'daemon_*.log' 2>/dev/null)
  [ -n "$all" ] || return 0
  # Asked after find, so a log find listed is open by the time lsof looks,
  # unless its daemon has exited. lsof prints resolved paths (/private/tmp
  # for /tmp), so compare names.
  open=$(lsof -Fn +d "$LOG_DIR" 2>/dev/null | sed -n 's|^n.*/||p')
  old=$(printf '%s\n' "$all" |
    SUP_OPEN="$open" awk -v cutoff="$cutoff" '
      BEGIN { n = split(ENVIRON["SUP_OPEN"], o, "\n"); for (i = 1; i <= n; i++) skip[o[i]] = 1 }
      { name = $0; sub(/.*\//, "", name); if (!(name in skip) && name < cutoff) print }' |
    sort -r | tail -n +"$keep")
  [ -n "$old" ] || return 0
  n=$(printf '%s\n' "$old" | wc -l | tr -d ' ')
  printf '%s\n' "$old" | tr '\n' '\0' | xargs -0 rm -f
  _sup_write "$(_sup_now) removed $n old run log(s); keeping at most $keep"
}

# Prune in the background, so that a big backlog does not hold up a spawn:
# the agent's 44,632 run logs took 72 s to delete at launchd's Background
# priority. Does nothing while an earlier background prune still runs.
sup_prune_run_logs_bg() {
  if [ -n "${SUP_PRUNE_PID:-}" ] && kill -0 "$SUP_PRUNE_PID" 2>/dev/null; then
    return 0
  fi
  sup_prune_run_logs &
  SUP_PRUNE_PID=$!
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

# Print the pid of a listening socket that a new daemon's bind to
# 127.0.0.1:DAEMON_PORT would collide with (one on 127.0.0.1 or on every
# address), or "?" when there is none or lsof cannot say. lsof walks every
# process's open files, so this costs 0.3 s on an idle Mac and several
# seconds on a busy one. netstat is faster but misses some processes'
# sockets on macOS 27 (one opened by the venv's Python 3.11, in testing).
sup_listener_pid() {
  local pid
  pid=$(lsof -nP -iTCP:"$DAEMON_PORT" -sTCP:LISTEN -Fpn 2>/dev/null |
    awk -v port="$DAEMON_PORT" '
      /^p/ { p = substr($0, 2) }
      !found && ($0 == "n127.0.0.1:" port || $0 == "n*:" port) { print p; found = 1 }')
  printf '%s\n' "${pid:-?}"
}

# Read `ps -Aww -o pid=,args=` lines on stdin and print the pid of each daemon
# process for DAEMON_PORT: `python -m prep.cli serve`, which both supervisors
# start, and the `prep serve` console script, which the VS Code extension
# starts, with any other flags. The port comes from --port N, --port=N or
# -p N, or is the CLI's default, 8400, when none is given.
_sup_daemon_pids_from_ps() {
  awk -v port="$DAEMON_PORT" '
    $0 ~ "[ /]prep([.]cli)? serve( |$)" {
      p = 8400
      if (match($0, " (--port[ =]|-p ?)[0-9]+( |$)")) {
        s = substr($0, RSTART, RLENGTH)
        gsub(/[^0-9]/, "", s)
        p = s
      }
      if (p + 0 == port + 0) print $1
    }'
}

# Succeed when pid $1 has connections on DAEMON_PORT but no listening socket:
# a daemon in uvicorn's graceful shutdown, which closes its listener first and
# then waits, with no time limit, for clients such as an SSE stream to hang
# up. A starting daemon has no connections on its port yet.
_sup_shutting_down() {
  lsof -nP -a -p "$1" -iTCP:"$DAEMON_PORT" -FnT 2>/dev/null | awk -v port="$DAEMON_PORT" '
    /^f/ { served = 0 }
    /^n/ { split(substr($0, 2), a, "->"); served = (a[2] != "" && a[1] ~ (":" port "$")) }
    /^TST=LISTEN$/ { listening = 1 }
    /^TST=/ && served { connected = 1 }
    END { exit !(connected && !listening) }'
}

# Print the pid of a daemon process for DAEMON_PORT that may still bind it,
# and fail when there is none. Skips a daemon that is shutting down and one
# this supervisor already waited the whole grace for. Called only between
# spawns, so it never finds this supervisor's own daemon.
sup_daemon_pid() {
  local pid
  for pid in $(ps -Aww -o pid=,args= 2>/dev/null | _sup_daemon_pids_from_ps); do
    case " ${SUP_GRACE_SPENT:-} " in *" $pid "*) continue ;; esac
    _sup_shutting_down "$pid" && continue
    printf '%s\n' "$pid"
    return 0
  done
  return 1
}

# Set SUP_STATE to held, starting or free, and SUP_PID to the pid behind it.
# With "quick", skip the listening-socket lookup: for the re-check under the
# spawn lock, which looks for what the other supervisor may have just
# started, a daemon process or an answering port.
_sup_port_state() {
  SUP_PID=""
  if sup_port_listening; then
    SUP_STATE=held
    return 0
  fi
  # A daemon that has stopped calling accept() still holds the port, but
  # once its accept queue is full macOS refuses some new connects. Look for
  # its listening socket before calling the port starting or free.
  if [ "${1:-}" != quick ]; then
    SUP_PID=$(sup_listener_pid)
    if [ "$SUP_PID" != "?" ]; then
      SUP_STATE=held
      return 0
    fi
  fi
  if SUP_PID=$(sup_daemon_pid); then
    SUP_STATE=starting
  else
    SUP_PID=""
    SUP_STATE=free
  fi
}

_sup_lock_path() {
  printf '%s\n' "${PREP_SUPERVISOR_SPAWN_LOCK:-/tmp/prep_daemon_${DAEMON_PORT}.spawnlock}"
}

# Take the lock both supervisors share for the moment between deciding to
# start a daemon and that daemon showing up in the other's check. Without it,
# two supervisors whose checks line up both find the port free and both start
# a daemon, and one of them exits on "[Errno 48]" after a full startup. A
# directory, because mkdir is atomic. Fails, with the holder's pid in
# SUP_LOCK_HOLDER, while another live supervisor holds it.
#
# A holder keeps it for a few seconds at most, so a lock whose holder is gone
# or that is over a minute old was left by a supervisor killed while holding
# it, and is taken over. Two supervisors finding such a lock at the same
# moment could both take it; that costs one daemon that cannot bind.
sup_take_spawn_lock() {
  local lock holder
  lock=$(_sup_lock_path)
  if ! mkdir "$lock" 2>/dev/null; then
    holder=$(cat "$lock/pid" 2>/dev/null)
    # An empty pid file is a holder between its mkdir and its write.
    if [ -z "$(find "$lock" -maxdepth 0 -mmin +1 2>/dev/null)" ] &&
      { [ -z "$holder" ] || kill -0 "$holder" 2>/dev/null; }; then
      SUP_LOCK_HOLDER=${holder:-?}
      return 1
    fi
    rm -f "$lock/pid"
    rmdir "$lock" 2>/dev/null
    if ! mkdir "$lock" 2>/dev/null; then
      SUP_LOCK_HOLDER="?"
      return 1
    fi
    sup_log "$(_sup_now) took over a spawn lock left by pid ${holder:-?}"
  fi
  printf '%s\n' "$$" >"$lock/pid"
  SUP_LOCK_HELD=1
}

sup_release_spawn_lock() {
  local lock
  [ "${SUP_LOCK_HELD:-0}" = 1 ] || return 0
  SUP_LOCK_HELD=0
  lock=$(_sup_lock_path)
  # Only our own: a lock the other supervisor took over is theirs now.
  if [ "$(cat "$lock/pid" 2>/dev/null)" = "$$" ]; then
    rm -f "$lock/pid"
    rmdir "$lock" 2>/dev/null
  fi
}

# Call right after starting a daemon, with the pid of the child just started.
# Keeps the spawn lock until the other supervisor's check would see the new
# daemon (a daemon process that was not there before, or the port answering)
# or the child has exited, for 10 s at most.
sup_spawn_started() {
  local child=$1 i=0 pid
  while [ "$i" -lt 100 ]; do
    kill -0 "$child" 2>/dev/null || break
    sup_port_listening && break
    for pid in $(ps -Aww -o pid=,args= 2>/dev/null | _sup_daemon_pids_from_ps); do
      case " ${SUP_SEEN_PIDS:-} " in *" $pid "*) ;; *) break 2 ;; esac
    done
    sleep 0.1
    i=$((i + 1))
  done
  sup_release_spawn_lock
}

# For the caller's exit trap: stop the poll sleep and a background prune, and
# give the spawn lock back.
sup_stop_helpers() {
  if [ -n "${SUP_SLEEP_PID:-}" ]; then
    kill "$SUP_SLEEP_PID" 2>/dev/null
  fi
  if [ -n "${SUP_PRUNE_PID:-}" ]; then
    pkill -P "$SUP_PRUNE_PID" 2>/dev/null
    kill "$SUP_PRUNE_PID" 2>/dev/null
  fi
  sup_release_spawn_lock
}

# Call before starting a daemon. Blocks while another daemon serves
# DAEMON_PORT, while something else holds it (a new daemon could not bind),
# while a daemon process is starting up to bind it, or while the other
# supervisor holds the spawn lock. Returns 0, holding the spawn lock, when the
# caller should start a daemon (then call sup_spawn_started), and 1 when
# STOP_FILE appeared.
#
# A free port starts a daemon at once only on the first check. After a wait
# the port must be free on two checks in a row: the other supervisor
# restarts its own daemon after a 1-5 s pause, and taking the port inside
# that pause would only swap owners.
#
# Logs once per change of state, not once per check.
sup_wait_for_free_port() {
  local poll grace state prev="" pid now since=0 began=0 spawn why
  poll=$(_sup_int "${PREP_SUPERVISOR_POLL_SEC:-}" 10)
  [ "$poll" -ge 1 ] || poll=1
  grace=$(_sup_int "${PREP_SUPERVISOR_STARTING_GRACE_SEC:-}" 120)
  while :; do
    if [ -f "$STOP_FILE" ]; then
      return 1
    fi
    now=$(date +%s)
    _sup_port_state
    state=$SUP_STATE
    pid=$SUP_PID
    spawn=0
    why=""

    case "$state" in
      free)
        if [ -z "$prev" ]; then
          spawn=1
        elif [ "$prev" = free ]; then
          spawn=1
          why="$(_sup_now) :$DAEMON_PORT is free after $((now - began))s of waiting; starting a daemon"
        fi
        ;;
      held)
        if [ "$prev" != held ]; then
          [ -n "$pid" ] || pid=$(sup_listener_pid)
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
          # Not again for this pid: a daemon stuck this long would cost every
          # later call the whole grace as well.
          SUP_GRACE_SPENT="${SUP_GRACE_SPENT:-} $pid"
          spawn=1
          why="$(_sup_now) pid $pid has not bound :$DAEMON_PORT in ${grace}s; starting a daemon anyway"
        fi
        ;;
    esac

    if [ "$spawn" = 1 ]; then
      if sup_take_spawn_lock; then
        # Look again while holding the lock: the other supervisor may have
        # started a daemon since the check above.
        _sup_port_state quick
        if [ "$SUP_STATE" = free ]; then
          if [ -n "$why" ]; then
            sup_log "$why"
          fi
          SUP_SEEN_PIDS=$(ps -Aww -o pid=,args= 2>/dev/null | _sup_daemon_pids_from_ps | tr '\n' ' ')
          return 0
        fi
        sup_release_spawn_lock
        # Neither free nor a state already logged: the next check logs what
        # it finds and needs two free checks to start a daemon.
        state=recheck
      else
        if [ "$prev" != locked ]; then
          sup_log "$(_sup_now) another supervisor is starting a daemon for :$DAEMON_PORT (pid $SUP_LOCK_HOLDER); waiting"
        fi
        state=locked
      fi
    fi

    if [ -z "$prev" ]; then
      began=$now
    fi
    prev=$state
    sup_sleep "$poll"
  done
}
