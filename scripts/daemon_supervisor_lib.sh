#!/bin/bash
# daemon_supervisor_lib.sh: what the daemon's two supervisors check before
# they start a daemon, and the bounds on their logs.
#
# Sourced, not run, by scripts/daemon_watchdog.sh (dev.sh's supervisor) and
# by scripts/launchagent_bootstrap.sh (the launchd agent's); troubleshoot.sh
# sources it for its daemon matcher. The agent sources the copy that
# install_launchagent.sh puts next to it on the internal disk, because
# launchd children cannot read scripts on /Volumes. Keep this file bash 3.2
# compatible: the agent runs under macOS /bin/bash.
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
# Tunables, read from the environment. Values must be plain decimal numbers;
# anything else gets the default, and 0 counts as 1 except for the cooldown.
# The crash guard's two are bounded: MIN_UPTIME is at least 5 (at 1, whole-
# second rounding ended a crash streak half the time), and COOLDOWN at most
# 3600, the longest crash pause.
#   PREP_SUPERVISOR_POLL_SEC            (10)   re-check interval while waiting
#   PREP_SUPERVISOR_STARTING_GRACE_SEC  (120)  how long to wait for a daemon
#                                              that is running but has not
#                                              bound the port yet
#   PREP_SUPERVISOR_HEALTH_TIMEOUT_SEC  (3)    timeout for GET /health
#   PREP_SUPERVISOR_KEEP_RUN_LOGS       (20)   run logs kept, the next run's
#                                              included
#   PREP_SUPERVISOR_HISTORY_MAX_KB      (5120) past this, history.log is cut
#                                              to its newest half
#   PREP_SUPERVISOR_MIN_UPTIME_SEC      (30)   a daemon that exits sooner is a
#                                              fast crash
#   PREP_SUPERVISOR_CRASH_COOLDOWN_SEC  (5)    wait after a fast crash
#
# PREP_SUPERVISOR_SPAWN_LOCK moves the spawn lock (default
# /tmp/prep_daemon_<port>.spawnlock). It is for the tests: both supervisors
# must see the same path, and the agent's plist does not carry it.
#
# Give each supervisor its own LOG_DIR; the defaults differ. Two that share
# one never delete each other's live run log, because pruning skips any log
# a process still has open, but both trim the same history.log and can lose
# a few of each other's lines when they do.

# This file's own state. Cleared when it is sourced, so a value inherited from
# the environment (an exported SUP_SLEEP_PID, say) is never trusted: the exit
# path signals SUP_SLEEP_PID and SUP_PRUNE_PID.
SUP_SLEEP_PID=""
SUP_PRUNE_PID=""
SUP_SEEN_PIDS=""
SUP_GRACE_SPENT=""
SUP_LOCK_HELD=0
SUP_LOCK_WARNED=0
SUP_TAKEOVER_HELD=0

# Print $1 if it is a plain decimal number, else the default $2. A leading
# zero is refused (bash reads 08 as a bad octal number and 010 as 8), and so
# is anything of ten or more digits, which 64-bit arithmetic can overflow.
_sup_int() {
  case "${1:-}" in
    '' | *[!0-9]* | 0?* | ??????????*) printf '%s\n' "$2" ;;
    *) printf '%s\n' "$1" ;;
  esac
}

# _sup_int, with 0 counted as 1: for settings where 0 would mean no limit
# (curl --max-time 0) or a busy loop.
_sup_min1() {
  local v
  v=$(_sup_int "${1:-}" "$2")
  [ "$v" -ge 1 ] || v=1
  printf '%s\n' "$v"
}

_sup_now() { date -u +%Y-%m-%dT%H:%M:%SZ; }

# The crash-loop guard's settings, the same for both supervisors.
sup_read_crash_settings() {
  MIN_UPTIME=$(_sup_int "${PREP_SUPERVISOR_MIN_UPTIME_SEC:-}" 30)
  [ "$MIN_UPTIME" -ge 5 ] || MIN_UPTIME=5
  COOLDOWN=$(_sup_int "${PREP_SUPERVISOR_CRASH_COOLDOWN_SEC:-}" 5)
  [ "$COOLDOWN" -le 3600 ] || COOLDOWN=3600
  MAX_FAST_CRASHES=5
}

# Sleep $1 seconds so that a TERM trap can cut it short. bash runs a trap only
# between commands, and a foreground sleep is one command (launchd SIGKILLs
# the agent ExitTimeOut after its TERM: 20 s, set in the plist). The pid lets
# the trap kill the sleep too, through sup_stop_helpers, instead of leaving it
# behind.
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
  max_kb=$(_sup_min1 "${PREP_SUPERVISOR_HISTORY_MAX_KB:-}" 5120)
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
# supervisor's own shell calls this, so only it ever trims, and not while its
# background prune runs: a line the prune appended between the trim's tail
# and its mv would be lost.
sup_log() {
  _sup_prune_running || sup_cap_history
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
  keep=$(_sup_min1 "${PREP_SUPERVISOR_KEEP_RUN_LOGS:-}" 20)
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

# Succeed while this shell's background prune is still running, and forget
# its pid once it has finished. The pid alone cannot tell: after the prune
# exits, the next process to get that pid could be anything, and the exit
# trap would signal it. bash's own job table can: `jobs -l` says Running or
# Done for the jobs this shell started (`jobs -p` lists finished ones too).
_sup_prune_running() {
  [ -n "${SUP_PRUNE_PID:-}" ] || return 1
  case "$(jobs -l 2>/dev/null)" in
    *" $SUP_PRUNE_PID Running"*) return 0 ;;
  esac
  SUP_PRUNE_PID=""
  return 1
}

# Prune in the background, so that a big backlog does not hold up a spawn:
# the agent's 44,632 run logs took 72 s to delete when it ran at launchd's
# Background priority (it runs as Standard now). Does nothing while an
# earlier background prune still runs.
sup_prune_run_logs_bg() {
  _sup_prune_running && return 0
  sup_prune_run_logs &
  SUP_PRUNE_PID=$!
}

# Print pid $1 and every process below it, from one ps snapshot. The prune's
# lsof, sed, xargs and rm run in command substitutions and pipelines, so most
# of them are its grandchildren, which `pkill -P` does not reach.
_sup_tree() {
  ps -Ao pid=,ppid= 2>/dev/null | awk -v root="$1" '
    { kids[$2] = kids[$2] " " $1 }
    END {
      n = 1; q[1] = root
      for (i = 1; i <= n; i++) {
        print q[i]
        m = split(kids[q[i]], k, " ")
        for (j = 1; j <= m; j++) q[++n] = k[j]
      }
    }'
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
  # At least 1: curl --max-time 0 waits forever on a hung daemon.
  timeout=$(_sup_min1 "${PREP_SUPERVISOR_HEALTH_TIMEOUT_SEC:-}" 3)
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time "$timeout" \
    "http://127.0.0.1:$DAEMON_PORT/health" 2>/dev/null)
  [ "$code" = 200 ]
}

# Print the pid of a listening socket that a new daemon's bind to
# 127.0.0.1:DAEMON_PORT would collide with (one on 127.0.0.1 or on every IPv4
# address), or "?" when there is none or lsof cannot say. An IPv6-only
# listener on [::] does not count: it leaves 127.0.0.1 free, and lsof shows
# it as *:PORT too, told apart only by its IPv6 type. lsof walks every
# process's open files, so this costs 0.3 s on an idle Mac and several
# seconds on a busy one. netstat is faster but misses some processes'
# sockets on macOS 27 (one opened by the venv's Python 3.11, in testing).
sup_listener_pid() {
  local pid
  pid=$(lsof -nP -iTCP:"$DAEMON_PORT" -sTCP:LISTEN -Fptn 2>/dev/null |
    awk -v port="$DAEMON_PORT" '
      /^p/ { p = substr($0, 2) }
      /^t/ { t = substr($0, 2) }
      !found && ($0 == "n127.0.0.1:" port || ($0 == "n*:" port && t == "IPv4")) { print p; found = 1 }')
  printf '%s\n' "${pid:-?}"
}

# Read `ps -Aww -o pid=,args=` lines on stdin and print the pid of each daemon
# process for DAEMON_PORT. The ways a daemon is started, and their default
# ports:
#   python -m prep.cli serve           both supervisors             8400
#   python <venv>/bin/prep serve       the console script           8400
#   python -m prep.server, -m prep,    run_daemon's other entry     8400
#     python <root>/src/prep/server.py
#   <app>/prep-daemon[-<target>]       the desktop app's sidecar    8400
#   uvicorn prep.server:app            by hand, --reload            8000
# with any other flags. The port comes from --port N or --port=N, and for the
# CLI also -p N or -pN; a port that is not a plain number means no match (that
# process cannot start). A command line that only mentions these, such as
# `grep "prep serve"` or `pytest -k "prep serve"`, does not match: the program
# must be the first word, or the first few when its path has spaces in it.
#
# ps joins the arguments with spaces, so a path with spaces in it (the
# program's or the script's) comes out as several words. Words after an
# absolute path are tried as the rest of it, but a joined path counts only
# when that file exists: by their shape alone, `<venv>/bin/mypy
# src/prep/server.py` reads as the script "<venv>/bin/mypy src/prep/server.py",
# and a lint or test run of the server file was taken for a daemon.
_sup_daemon_pids_from_ps() {
  local pid prog_path script_path
  # Fields: the pid, then the joined program and script paths to look for
  # (empty when not joined), split by \037, which IFS does not collapse.
  awk -v port="$DAEMON_PORT" '
    function base(s) { sub(/.*\//, "", s); return s }
    function isprog(b) {
      return b ~ /^[Pp]ython[0-9.]*$/ || b == "prep" || b == "uvicorn" || b ~ /^prep-daemon(-.+)?$/
    }
    {
      # Words after the first can continue its path only when they are not
      # paths or options of their own, and the program word then holds a /.
      prog = 0; progpath = ""; scriptpath = ""
      for (i = 2; i <= NF && i <= 8; i++) {
        if (i > 2 && ($2 !~ /^\// || $i ~ /^[\/-]/)) break
        if (isprog(base($i)) && (i == 2 || $i ~ /\//)) { prog = i; break }
      }
      if (!prog) next
      if (prog > 2) {
        progpath = $2
        for (i = 3; i <= prog; i++) progpath = progpath " " $i
      }
      b = base($prog); j = prog + 1; kind = ""
      if (b ~ /^[Pp]ython/) {
        # Skip the interpreter options; -X and -W take a value.
        while (j <= NF && $j ~ /^-/ && $j != "-m" && $j != "-c") j += ($j == "-X" || $j == "-W") ? 2 : 1
        if ($j == "-m") {
          mod = $(j + 1); j += 2
          if (mod == "prep.cli" && $j == "serve") { kind = "cli"; j++ }
          else if (mod == "prep.server" || mod == "prep") kind = "server"
          else if (mod == "uvicorn") kind = "uvicorn"
        } else if (j <= NF && $j != "-c") {
          # The script: its path may have spaces in it as well, so try it
          # joined with the words after it, by the rule for the program.
          cand = $j
          for (k = j; k <= NF && k < j + 6; k++) {
            if (k > j) {
              if ($j !~ /^\// || $k ~ /^[\/-]/) break
              cand = cand " " $k
            }
            s = base(cand)
            if (s == "prep" && $(k + 1) == "serve") kind = "cli"
            else if (cand ~ /(^|\/)prep\/server[.]py$/) kind = "server"
            else if (s == "uvicorn") kind = "uvicorn"
            if (kind != "") {
              if (k > j) scriptpath = cand
              j = k + (kind == "cli" ? 2 : 1)
              break
            }
          }
        }
      } else if (b == "prep") {
        if ($j == "serve") { kind = "cli"; j++ }
      } else if (b == "uvicorn") {
        kind = "uvicorn"
      } else {
        kind = "server"
      }
      if (kind == "") next
      p = 8400
      if (kind == "uvicorn") {
        app = 0
        for (k = j; k <= NF; k++) if ($k == "prep.server:app") app = 1
        if (!app) next
        p = 8000
      }
      bad = 0
      for (k = j; k <= NF; k++) {
        if ($k == "--port" || (kind == "cli" && $k == "-p")) v = (k < NF) ? $(k + 1) : ""
        else if ($k ~ /^--port=/) v = substr($k, 8)
        else if (kind == "cli" && $k ~ /^-p./) v = substr($k, 3)
        else continue
        if (v ~ /^[0-9]+$/) p = v; else bad = 1
      }
      if (!bad && p + 0 == port + 0) print $1 "\037" progpath "\037" scriptpath
    }' | while IFS=$'\037' read -r pid prog_path script_path; do
    [ -z "$prog_path" ] || [ -f "$prog_path" ] || continue
    [ -z "$script_path" ] || [ -f "$script_path" ] || continue
    printf '%s\n' "$pid"
  done
}

# Print what daemon pid $1 has on DAEMON_PORT, asked once 127.0.0.1:PORT
# refused a connect:
#   bound    a listening socket where sup_listener_pid looks (127.0.0.1, or
#            every IPv4 address): a daemon that bound the port after that
#            connect and that lookup, which run seconds apart on a busy Mac.
#            Not a listener elsewhere: it was starting when the connect ran.
#   listen   a listening socket only on some other address: [::] alone, for
#            a daemon started with `--host ::`. A new daemon could bind
#            127.0.0.1 beside it and serve the same data, so the port is held.
#   closing  connections but no listening socket: a daemon in uvicorn's
#            graceful shutdown. It closes its listener first, waits for the
#            requests still open (a stalled one, or an MCP tool call in
#            flight) for up to PREP_SHUTDOWN_GRACE_SEC, 5 s, since run_daemon
#            in src/prep/api/shutdown.py, with no limit before it, and then
#            runs the app's shutdown. /events and /mcp/sse end themselves on
#            stop.
#   none     neither: a daemon still starting up.
_sup_daemon_sockets() {
  lsof -nP -a -p "$1" -iTCP:"$DAEMON_PORT" -FntT 2>/dev/null | awk -v port="$DAEMON_PORT" '
    /^f/ { served = 0; t = ""; name = "" }
    /^t/ { t = substr($0, 2) }
    /^n/ {
      name = substr($0, 2)
      split(name, a, "->")
      served = (a[2] != "" && a[1] ~ (":" port "$"))
    }
    /^TST=LISTEN$/ {
      if (name == "127.0.0.1:" port || (name == "*:" port && t == "IPv4")) bound = 1
      else listening = 1
    }
    /^TST=/ && served { connected = 1 }
    END { print (bound ? "bound" : (listening ? "listen" : (connected ? "closing" : "none"))) }'
}

# Print "pid@start-time" for pid $1, which a later process given the same pid
# does not share.
_sup_proc_key() {
  printf '%s@%s\n' "$1" "$(ps -o lstart= -p "$1" 2>/dev/null | tr -s ' ' '_')"
}

# Print the pid of a daemon process for DAEMON_PORT that may still bind it,
# and fail when there is none; return 2, with its pid, for a daemon that
# already listens on the port, but only elsewhere than 127.0.0.1 (see
# _sup_daemon_sockets). One that has just bound 127.0.0.1 counts as still
# starting, as it was when the connect ran: the next check finds the port
# held and logs who holds it. Skips a daemon that is shutting down and one
# this supervisor already waited the whole grace for (SUP_GRACE_SPENT, keyed
# by start time, so a new process that reuses the pid is not skipped).
# Called only between spawns, so it never finds this supervisor's own
# daemon.
sup_daemon_pid() {
  local pid
  for pid in $(ps -Aww -o pid=,args= 2>/dev/null | _sup_daemon_pids_from_ps); do
    case " ${SUP_GRACE_SPENT:-} " in
      *" $pid@"*)
        case " $SUP_GRACE_SPENT " in *" $(_sup_proc_key "$pid") "*) continue ;; esac
        ;;
    esac
    case "$(_sup_daemon_sockets "$pid")" in
      closing) continue ;;
      listen)
        printf '%s\n' "$pid"
        return 2
        ;;
    esac
    printf '%s\n' "$pid"
    return 0
  done
  return 1
}

# Set SUP_STATE to held, starting or free, and SUP_PID to the pid behind it;
# SUP_HELD_ELSEWHERE=1 for a daemon that listens on the port, but not on
# 127.0.0.1. With "quick", skip the listening-socket lookup: for the re-check
# under the spawn lock, which looks for what the other supervisor may have
# just started, a daemon process or an answering port.
_sup_port_state() {
  local rc
  SUP_PID=""
  SUP_HELD_ELSEWHERE=0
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
  SUP_PID=$(sup_daemon_pid)
  rc=$?
  case "$rc" in
    0) SUP_STATE=starting ;;
    2)
      SUP_STATE=held
      SUP_HELD_ELSEWHERE=1
      ;;
    *)
      SUP_PID=""
      SUP_STATE=free
      ;;
  esac
}

_sup_lock_path() {
  printf '%s\n' "${PREP_SUPERVISOR_SPAWN_LOCK:-/tmp/prep_daemon_${DAEMON_PORT}.spawnlock}"
}

# Succeed when $1 is the pid of a live process. ps, not kill -0, which fails
# with EPERM for another account's process.
_sup_alive() {
  case "${1:-}" in '' | *[!0-9]*) return 1 ;; esac
  ps -p "$1" >/dev/null 2>&1
}

# Succeed when the spawn lock $1, whose pid file holds $2, was left by a
# supervisor killed while holding it: its holder is gone, or it is over a
# minute old (a holder keeps it for a few seconds at most). An empty pid file
# is a holder between its mkdir and its write.
_sup_lock_stale() {
  [ -n "$(find "$1" -maxdepth 0 -mmin +1 2>/dev/null)" ] && return 0
  [ -n "${2:-}" ] && ! _sup_alive "$2"
}

# Succeed when path $1 is something other than a directory: a symlink, which
# the takeover's rm would follow into another directory, or a file. Asked
# positively, so a lock directory that its holder removes during the test is
# not taken for one.
_sup_not_a_dir() {
  [ -L "$1" ] || [ -f "$1" ] || [ -p "$1" ] || [ -S "$1" ] || [ -b "$1" ] || [ -c "$1" ]
}

# mkdir $1 for a lock: succeed only when this call made the directory. BSD's
# and GNU's mkdir fail when it is there. Ubuntu 25.10 and later install the
# uutils mkdir as mkdir. The one on Ubuntu 26.04 (0.10.0) looks for the
# directory first, and when its mkdir(2) then fails on one that appeared in
# between, it finds a directory there and reports success: of two calls racing
# for one path both succeeded in 212 of 400 trials, and two supervisors both
# took the spawn lock. Ubuntu installs GNU's beside it as gnumkdir, which is
# used when it is there. On a system with a mkdir like that and no gnumkdir
# the locks can still be taken twice.
_sup_mkdir() {
  if command -v gnumkdir >/dev/null 2>&1; then
    gnumkdir "$1" 2>/dev/null
  else
    mkdir "$1" 2>/dev/null
  fi
}

# mkdir $1, and once more when that failed with nothing there: its holder may
# have removed it in between. Returns 0 when made, 1 when a directory is
# there, 2 when it cannot be created (a read-only or missing parent).
_sup_mkdir_lock() {
  _sup_mkdir "$1" && return 0
  [ -d "$1" ] && return 1
  _sup_mkdir "$1" && return 0
  [ -d "$1" ] && return 1
  return 2
}

# Take LOCK.takeover ($1.takeover). Returns 0 when taken, 1 while another
# supervisor holds it, 2 when it cannot be used.
#
# One left by a supervisor killed inside a takeover (SIGKILL: any other
# signal releases it in sup_stop_helpers) is removed once it is a minute
# old, and this call returns 1: the lock is taken on a later check, a poll
# away. Not in the same call: the age check and the rmdir are two steps, so
# a second supervisor whose age check came before this one's rmdir could
# remove the fresh lock this one had just made, and both took the spawn lock
# over (11 of 120 two-supervisor trials). Now that rmdir has to lag its
# check by a whole poll to do that.
#
# An old one that is still there, still old, after a failed rmdir cannot be
# used (not empty, another account's, a read-only folder). A failed rmdir
# that leaves no lock, or a fresh one, means another supervisor removed it
# first, and possibly took it since: busy, not unusable.
_sup_take_takeover() {
  local t="$1.takeover" r
  _sup_mkdir_lock "$t"
  r=$?
  if [ "$r" = 1 ] && [ -n "$(find "$t" -maxdepth 0 -mmin +1 2>/dev/null)" ]; then
    rmdir "$t" 2>/dev/null && return 1
    [ -n "$(find "$t" -maxdepth 0 -mmin +1 2>/dev/null)" ] && return 2
    return 1
  fi
  if [ "$r" = 0 ]; then
    SUP_TAKEOVER_HELD=1
  fi
  return "$r"
}

_sup_release_takeover() {
  [ "${SUP_TAKEOVER_HELD:-0}" = 1 ] || return 0
  SUP_TAKEOVER_HELD=0
  rmdir "$(_sup_lock_path).takeover" 2>/dev/null
}

# The spawn lock cannot be used. Log that once and go on without it, as the
# supervisors did before it existed: the worst that costs is one daemon that
# cannot bind, where waiting for the lock would leave the port down for good.
_sup_lock_unusable() {
  if [ "${SUP_LOCK_WARNED:-0}" != 1 ]; then
    SUP_LOCK_WARNED=1
    sup_log "$(_sup_now) cannot use the spawn lock $(_sup_lock_path): $1; starting daemons without it"
  fi
  SUP_LOCK_HELD=0
}

# Take the lock both supervisors share for the moment between deciding to
# start a daemon and that daemon showing up in the other's check. Without it,
# two supervisors whose checks line up both find the port free and both start
# a daemon, and one of them exits on "[Errno 48]" after a full startup. A
# directory, because mkdir is atomic. Fails, with the holder's pid in
# SUP_LOCK_HOLDER, while another live supervisor holds it. Succeeds without
# the lock (SUP_LOCK_HELD=0) when the lock cannot be used at all.
#
# A stale lock (see _sup_lock_stale) is taken over under a second lock,
# LOCK.takeover, so that of two supervisors finding it stale at once only one
# replaces it; without that, the second one's rm removed the first one's
# fresh lock and both started a daemon.
#
# Going on without the lock gives up what it is for: two supervisors that
# both cannot use it can again both start a daemon, and one of them exits on
# "[Errno 48]". The default path in /tmp is usable; an unusable one is a
# setting or a mess to clean up, and the log says which.
sup_take_spawn_lock() {
  local lock holder took=0 r
  lock=$(_sup_lock_path)
  SUP_LOCK_HELD=0
  if _sup_not_a_dir "$lock" || _sup_not_a_dir "$lock.takeover"; then
    _sup_lock_unusable "it is not a directory"
    return 0
  fi
  _sup_mkdir_lock "$lock"
  r=$?
  if [ "$r" = 2 ]; then
    _sup_lock_unusable "it cannot be created"
    return 0
  fi
  if [ "$r" = 1 ]; then
    holder=$(cat "$lock/pid" 2>/dev/null)
    SUP_LOCK_HOLDER=${holder:-?}
    _sup_lock_stale "$lock" "$holder" || return 1
    _sup_take_takeover "$lock"
    r=$?
    if [ "$r" = 1 ]; then
      # Another supervisor is taking it over.
      SUP_LOCK_HOLDER="?"
      return 1
    elif [ "$r" = 2 ]; then
      _sup_lock_unusable "its takeover lock $lock.takeover cannot be used"
      return 0
    fi
    # Read it again under the takeover lock: it may have been replaced.
    holder=$(cat "$lock/pid" 2>/dev/null)
    if _sup_lock_stale "$lock" "$holder"; then
      rm -f "$lock/pid"
      rmdir "$lock" 2>/dev/null
      _sup_mkdir "$lock" && took=1
    fi
    _sup_release_takeover
    if [ "$took" != 1 ]; then
      holder=$(cat "$lock/pid" 2>/dev/null)
      if _sup_lock_stale "$lock" "$holder"; then
        # Still there and still stale: not ours to remove (another account's).
        _sup_lock_unusable "a stale lock left by pid ${holder:-?} cannot be removed"
        return 0
      fi
      # Someone else's fresh lock.
      SUP_LOCK_HOLDER=${holder:-?}
      return 1
    fi
    sup_log "$(_sup_now) took over a spawn lock left by pid ${holder:-?}"
  fi
  if ! printf '%s\n' "$$" >"$lock/pid" 2>/dev/null; then
    rmdir "$lock" 2>/dev/null
    _sup_lock_unusable "its pid file cannot be written"
    return 0
  fi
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

# For every exit of the caller: stop the poll sleep and a background prune
# with everything it started, and give the spawn lock (and a takeover lock
# held at that moment) back.
sup_stop_helpers() {
  if [ -n "${SUP_SLEEP_PID:-}" ]; then
    kill "$SUP_SLEEP_PID" 2>/dev/null
    SUP_SLEEP_PID=""
  fi
  if _sup_prune_running; then
    # The prune first, so it starts nothing more, then what it started.
    # shellcheck disable=SC2046
    kill $(_sup_tree "$SUP_PRUNE_PID") 2>/dev/null
    SUP_PRUNE_PID=""
  fi
  _sup_release_takeover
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
# The starting grace is timed per process: when the starting daemon changes
# (one died during its startup and the other supervisor started another),
# the new one gets the whole grace.
#
# Logs once per change of state, not once per check.
sup_wait_for_free_port() {
  local poll grace state prev="" pid now since=0 since_pid="" began=0 spawn why
  local elsewhere prev_elsewhere=0
  poll=$(_sup_min1 "${PREP_SUPERVISOR_POLL_SEC:-}" 10)
  grace=$(_sup_min1 "${PREP_SUPERVISOR_STARTING_GRACE_SEC:-}" 120)
  while :; do
    if [ -f "$STOP_FILE" ]; then
      return 1
    fi
    now=$(date +%s)
    _sup_port_state
    state=$SUP_STATE
    pid=$SUP_PID
    elsewhere=$SUP_HELD_ELSEWHERE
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
        # Logged again when the holder turns from one kind to the other
        # with no free check between: a daemon on [::] alone gives way to
        # one on 127.0.0.1.
        if [ "$prev" != held ] || [ "$elsewhere" != "$prev_elsewhere" ]; then
          [ -n "$pid" ] || pid=$(sup_listener_pid)
          if [ "$elsewhere" = 1 ]; then
            sup_log "$(_sup_now) a daemon for :$DAEMON_PORT (pid $pid) listens on that port, though not on 127.0.0.1 (IPv6 only?); not starting another beside it, re-checking every ${poll}s"
          elif sup_daemon_healthy; then
            sup_log "$(_sup_now) :$DAEMON_PORT is served by a healthy daemon (pid $pid) that this supervisor did not start; not starting another, re-checking every ${poll}s"
          else
            sup_log "$(_sup_now) :$DAEMON_PORT is held by pid $pid, which does not answer /health; a new daemon could not bind, re-checking every ${poll}s"
          fi
        fi
        ;;
      starting)
        if [ "$prev" != starting ] || [ "$pid" != "$since_pid" ]; then
          since=$now
          since_pid=$pid
          sup_log "$(_sup_now) a daemon for :$DAEMON_PORT is starting (pid $pid); waiting up to ${grace}s for it to bind"
        elif [ $((now - since)) -ge "$grace" ]; then
          # Not again for this process: a daemon stuck this long would cost
          # every later call the whole grace as well.
          SUP_GRACE_SPENT="${SUP_GRACE_SPENT:-} $(_sup_proc_key "$pid")"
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
    prev_elsewhere=$elsewhere
    sup_sleep "$poll"
  done
}
