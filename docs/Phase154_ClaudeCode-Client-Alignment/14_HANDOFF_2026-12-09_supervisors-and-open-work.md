# Phase 154 handoff: the :8400 supervisors, the side branches and the open plan tasks

Phase 154 · reference (handoff) · 2026-12-09

Written on 2026-12-09 for the next agent by the session "Claude Code review and MCP improvements" (`local_b398ca80-fea3-47f8-b015-0854d97a0fcc`). You need nothing from that session. Everything is in this file, in git, and in the notes folder named under "Evidence". This file records state; the section "Next steps" is the only part that tells you what to do. Five agents fact-checked it against git, the code and the live machine (run `wf_0aead662-b36`) before it was committed.

## Status

| Thread | State |
|---|---|
| Phase 154 fixes C2, C3 layers 1-2, H1 (plan tasks 0.9-0.11, 1.1-1.3, 2.3-2.5) | On `main` since `2a341bc1` (2026-11-18), and on `origin/main` since the push of `f0d5a18c` on 2026-12-01. Live since the daemon restart of 2026-11-27. |
| :8400 supervisor fixes (the "port fight" between dev.sh's watchdog and the launchd agent) | All merged into `main`, through `0b9e42d0`. The agent was reinstalled from it on 2026-12-09 at 13:43Z and checked live. |
| dev.sh | Still runs the `a8fe75a1` versions of its scripts, read when it started on 2026-12-05. A restart picks up the current ones; see "Decisions waiting on Eric". |
| Live-daemon test guard | Branch `claude/clever-bhabha-b43060`. Checked, not merged. |
| Fixes for about 50 failing tests | Branch `claude/quizzical-jennings-9fd689`. Not checked by this session, not merged. |
| CLAUDE.md text for the supervisor changes | A patch in the notes folder. Applies cleanly to `main`, not applied. |
| Stored trace graphs | Graphs built before the 2026-11-27 engine rebuild stay pre-H1 until re-parsed (plan task 2.1). SourcePrep's own graph was rebuilt on 2026-12-08 and has H1's import edges. |
| Push | `origin/main` is at `457410a7` (pushed 2026-12-08). Everything after it, listed under "Git", is local only. |

Eric decides every merge, install, restart and push. Ask him first; nothing in this file is a standing go-ahead.

## Where things are

### Git

- `main` holds, after `origin/main` (`457410a7`), oldest first: `49941893`, `5cdba148`, `7f2d892f` (supervisor fixes), `a78e9563` (their merge), `824e241c` (Phase 153 handoff doc, another stream), `0b9e42d0` (installer race fix), and the commit that added this file.
- The main checkout at `/Volumes/4TB-BAD/HumanAI/CoDRAG` has about 94 uncommitted entries that belong to other sessions, including the Phase 153 draft (see `docs/Phase153_SwarmConcurrencyRealism/03_HANDOFF_2026-12-09_finish-and-merge.md`) and a modified `.claude/launch.json`. Never commit, stash or revert them. The merges into `main` this round (`a78e9563`, a real merge of `claude/great-borg-5ec3de`, and the fast-forwards to `0b9e42d0` and to this file's commit) touched none of those paths. Before any merge, check with `git status --porcelain -- <paths the merge changes>`.
- `claude/great-borg-5ec3de` (worktree `.claude/worktrees/great-borg-5ec3de`) is at `0b9e42d0`. Its work is fully merged.
- `claude/clever-bhabha-b43060` (worktree `.claude/worktrees/clever-bhabha-b43060`): `e108436b` and `558b7ac3` on top of `02a71c45`, tests only. 8 commits behind `main` when this was written.
- `claude/quizzical-jennings-9fd689` (worktree `.claude/worktrees/quizzical-jennings-9fd689`): 19 commits on top of `02a71c45`, ending at `34c2da54`. The first two are the guard's commits, so merging this branch also merges the guard. It changes 30 files, two of them under `src/`: `src/prep/api/envelope.py` (a non-JSON request body crashed the 400 handler) and `src/prep/services/pipeline/manifest_store.py` (the manifest age summary left out the five Finalize stages).
- This file and its row in `README.md` were committed on `claude/pensive-mahavira-cf2a5d` (worktree `.claude/worktrees/pensive-mahavira-cf2a5d`) and fast-forwarded into `main`.
- `git stash list` has eight entries from other work (`stash@{0}` to `stash@{7}`, made 2026-02-02 to 2026-07-18). `stash@{1}` is the 2026-05-31 pre-merge stash that Eric has not reviewed. Leave all of them.

### Live processes

As of 2026-12-09 13:43Z. Pids change; "Checking the live state" below shows how to read the current ones.

| Pid | Process | Priority | Notes |
|---|---|---|---|
| 61016 | `scripts/dev.sh`, started 2026-12-05 12:55 local | PRI 31 | Holds `a8fe75a1`'s dev.sh in memory |
| 61970 | `scripts/daemon_watchdog.sh`, dev.sh's child | PRI 31 | Runs `a8fe75a1`'s watchdog and supervisor lib |
| 87205 | the daemon, `python -m prep.cli serve --port 8400`, the watchdog's child, started 2026-12-09 00:14 local | PRI 31 | Listens on 127.0.0.1:8400; every MCP client goes through it |
| 87207 | a second `daemon_watchdog.sh` process, the daemon's child | PRI 31 | Not a supervisor: the `> >(tee ...)` subshell of `a8fe75a1`'s watchdog, fixed with `exec tee` on `main`. `pgrep -f daemon_watchdog.sh` lists it too. Leave it alone; it goes away when dev.sh restarts |
| 33847 | the launchd agent `com.magneticanomaly.sourceprep.daemon`, running `~/.local/share/sourceprep/launchagent/launchagent_bootstrap.sh` | PRI 20 | ProcessType Standard (launchd spawn type "daemon (3)"), ExitTimeOut 20. Standing by: its `history.log` says ":8400 is served by a healthy daemon (pid 87205) that this supervisor did not start" |

The agent's copies of `launchagent_bootstrap.sh` and `daemon_supervisor_lib.sh` are identical to `main`'s. `a78e9563` and `0b9e42d0` have the same blobs for those two files and for `dev.sh`; only the installer differs.

### The supervisor changes in short

- `a8fe75a1`, installed 2026-12-01: the two supervisors share a spawn lock, and each one stands by while the other's daemon serves the port.
- `a78e9563`, installed 2026-12-09 00:52Z: the agent runs as ProcessType Standard (PRI 20) instead of Background (PRI 4), where each of its `lsof` and `ps` checks took 12-70 s under load and a takeover took 398 s. ExitTimeOut is 20 s. It also has the fixes for what the checks of `fec10ca2` and `49941893` found (rounds 2 and 3: `49941893`, `5cdba148`, `7f2d892f`). The round-4 check of `7f2d892f` confirmed those fixes; its own findings are not fixed (see "Left from the supervisor check rounds"). The first installer run failed: `launchctl bootout` returned before launchd had dropped the old job, the bootstrap 79 ms later got "Bootstrap failed: 5: Input/output error" (launchd: "37: Operation already in progress"; launchd dropped the old job 37 ms after that), and `set -e` ended the script with no agent loaded. dev.sh's daemon kept :8400 up. A second run loaded the agent.
- `0b9e42d0`, installed 2026-12-09 13:43Z: after the bootout the installer polls `launchctl print` until launchd has dropped the job, for at most the job's exit timeout plus 15 s. It enables the service before the bootstrap, retries on rc 5 while the service still exists, and, when it gives up, says the agent was not loaded ("NOT loaded", or "this install did not load the agent" while launchd still has a service under the label). `--unload` waits the same way. In launchd's log of this install, the old agent was gone 104 ms after the bootout and the bootstrap succeeded on the first try.

The full change list for every round is `daemon-port-fight-fix.md` in the notes folder. Its status lines were written before `0b9e42d0` was merged and installed ("NOT merged, NOT installed", agent pid 8900); for current status, this file supersedes them.

## Rules

These are Eric's standing instructions for this work, plus two lessons from this work's sessions (the last two items).

- Push only when Eric says push. Site deploys are gated: Netlify and `.github/workflows/deploy-websites.yml` deploy only when the pushed tip commit's message contains `[deploy]` (since `2e604f06b`). None of the local commits has it. Never write `[deploy]` in a commit message unless Eric asks for a deploy.
- Commit messages have a subject and body only: no `Co-Authored-By` or any other trailer, and no "Generated with" line.
- Never amend a commit on `main`. Never use a bare `git stash` or `git stash pop`. Never drop a stash entry.
- Merge a side session's branch only when Eric asks for that merge. Never push those branches.
- No daemon restart, dev.sh restart, `maturin` or `pip` into the shared `.venv`, or deletion of logs without Eric's go-ahead.
- Never run `scripts/dev.sh` from a session. It runs in Eric's terminal.
- Real `launchctl`: only `print`, `print-disabled` and `list`, unless Eric has approved an install.
- Run `scripts/install_launchagent.sh` only from the main checkout. It roots the agent in the checkout the script lives in, so a run from a worktree makes the daemon serve that worktree's code, and breaks it once the worktree is deleted.
- Tests must never reach :8400, :8477 or the live `/tmp/prep_*` paths. Use `/Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/bin/pytest`. A run of the whole `tests/` directory calls live LLMs through `tests/test_swarm_stress.py::TestLiveCloud`: deselect it (the fix-50 branch gates it behind `PREP_LIVE_CLOUD_TESTS=1`).
- In `tests/test_daemon_supervisors.py`, the crash-pause and spawn-lock-wait tests time out at high load on every tree. Quote the load average next to any failure and rerun at lower load before calling it a regression.
- Never run a `/usr/bin` developer tool (`python3`, `git`) through a symlink or renamed copy: it opens Xcode's "Install Command Line Developer Tools" dialog. Use `.venv/bin/python` or bash for fakes.

## Decisions waiting on Eric

1. The agent's priority. ProcessType Standard puts the agent, and any daemon it starts, under a Utility QoS clamp: PRI 20, never higher. dev.sh's daemon runs at PRI 31. After a takeover, the daemon serving every MCP client therefore runs at PRI 20. That made no difference below load about 140, and some commands took 2-3 times as long above load 250. It is still far better than the old PRI 4. ProcessType Interactive would give PRI 31, as the GitHub runner agents on this Mac show. The change is two plist lines in `scripts/install_launchagent.sh` (`_render_plist`), the header comment, and the assertion in `tests/test_daemon_supervisors.py` that checks for "Standard".
2. Restarting dev.sh onto the current scripts. It ends the mixed state (`a8fe75a1` watchdog beside the current agent) and a known spawn-lock race in the old lib. Costs and side effects:
   - dev.sh's exit trap and its start both `kill -9` every listener on ports 5274, 6006 and 6007 (`scripts/dev.sh:54-56` and `:236-238`). At the last check those were another worktree's dashboard and Storybook and HomeColab's Storybook. Its start also SIGKILLs whatever listens on :8400 (`:220`) and runs `pkill -f "prep mcp"` (`:234`), which matched 33 processes of the Claude apps, Devin and Antigravity; those clients may not restart them.
   - While the agent is loaded, a restart most likely leaves the agent's daemon serving :8400. On dev.sh's exit its daemon stops and the agent takes the free port about 22-38 s later, plus 11-14 s of startup. On start, dev.sh's sweep lets the agent's next daemon survive and the new watchdog stands by ("usually the agent's", `scripts/dev.sh:262-266`). Every MCP client is then served at PRI 20 (decision 1), and precondition 2 of "Reinstalling the agent" no longer holds. Settle decision 1, and do any reinstall, before the restart.
   - Eric should press Ctrl-C once and wait for dev.sh to finish its cleanup. `cleanup_all` resets the traps first (`scripts/dev.sh:40`), so a second Ctrl-C kills dev.sh before it stops its watchdog, and the orphaned watchdog keeps its daemon on :8400 (round-3 check `wf_c142fdad-dad`).
3. The CLAUDE.md patch (`claude-md-port-fight-2026-12-03.patch` in the notes folder). It documents the supervisor changes and the installer's bootout wait. It also changes the dashboard port in CLAUDE.md from 5174 to 5274, which answers the CLAUDE.md side of Q138 ("Which port does the dashboard dev server use?") in favour of the value `dev.sh` and `vite.config.ts` use. Check that Eric agrees with that before applying it.
4. The test guard branch: merge it as it is, or first send its gaps (listed under "Open work") back to its session.
5. The fix-50 branch: needs an independent check before a merge. 13 tests still fail on it. 10 of them depend on the uncommitted Phase 153 work in the main checkout and pass against it; 3 are supervisor timing tests at load about 330.
6. Q128 and Q129 in `12_OPEN_QUESTIONS.md` (plan tasks 0.12 and 0.13): what deleting the last named scope means, and whether existing C2 victims are rebuilt at start-up or offered a rebuild.
7. Task 2.1. On 2026-11-27 this session asked "Do task 2.1 so stored graphs re-parse on the new engine by themselves?" (options: do task 2.1, or re-parse SourcePrep only) and got no answer. The second option is moot: SourcePrep's graph was rebuilt on 2026-12-08.
8. Sending the installer issues (the table under "Installer, after `0b9e42d0`") to the port-fight session `local_de0f1f4e-a7f6-47f4-b183-16a37351bda2`. This session asked at 13:44Z on 2026-12-09 and Eric has not answered; his next message asked for this handoff.
9. Pushing `main`.

## Open work

Line numbers are at `0b9e42d0` unless a revision is named.

### Installer, after `0b9e42d0`

All found by the check of `0b9e42d0` (run `wf_2b8439e3-898`) and confirmed by an independent refuter, except the plutil-test row: that one was rated older than `0b9e42d0` there and had already been found by the round-3 check (`wf_c142fdad-dad`). None blocks use.

| Issue | Where | Suggested fix |
|---|---|---|
| The wait for the old agent prints nothing for up to its exit timeout plus 15 s (35 s today). Ctrl-C or a closed terminal during it leaves no agent loaded and prints nothing. Before the fix the window was about 80 ms | `scripts/install_launchagent.sh` `_wait_service_gone` (about line 146) and the install branch (about line 340) | Print one line when the service is still registered after the bootout; trap INT, TERM and HUP between the bootout and the bootstrap and call `_not_loaded` |
| `_not_loaded` says a re-run or the next login loads the agent, also when launchd refused the plist itself | about line 206 | Have `_bootstrap` record why it gave up and word the advice by case |
| If `launchctl list` misses a loaded agent, the install skips the bootout, waits 35 s and then calls the agent "stopping or stuck" | about line 340; the same gate in `--unload` (about 294) and `--status` (about 288) | Decide on `_service_registered \|\| _plist_loaded` |
| A bootout that fails outright is hidden until the 35 s wait ends | about line 162 | Keep bootout's exit code and stderr. If it is non-zero and not 36, 3 or 113, report launchctl's message as a failed bootout and skip the wait |
| The whole-second clock makes the wait 34-35 s while the message says 35 s | about line 150 | Say "about Ns", or compare against the limit plus 1 |
| No test covers the bootstrap retry while launchd still has the service | lines 182-184 | A RacyLaunchd test whose stub hides the agent from `list` but not from `print` |
| No test covers the non-fatal log rename or `_not_loaded`'s "launchd still has a service" branch | lines 351-353 and 200-202 | Two RacyLaunchd tests |
| The racy `launchctl` stub ignores which service each call names, so an installer with the wrong label passes every installer test | `tests/test_daemon_supervisors.py` about line 1193 | Make the stub check the label |
| The plutil test runs an install whose daemon port defaults to 8400; only the failing plutil stub stops it before the port probe | `tests/test_daemon_supervisors.py` about line 2136 | Pass `PREP_DAEMON_PORT` set to a free port |

The session "Stop the launchagent crash-looping beside dev.sh" (`local_de0f1f4e-a7f6-47f4-b183-16a37351bda2`, branch `claude/great-borg-5ec3de`) wrote `0b9e42d0` and has the context for these.

### Supervisors and dev.sh

Found by the live check of the `a78e9563` install (run `wf_ec7deb88-997`). All were already there before `a78e9563`.

| Issue | Where | Suggested fix |
|---|---|---|
| dev.sh's exit and start kill every listener on 5274, 6006 and 6007, other sessions' included | `scripts/dev.sh:54-56`, `:236-238`, `kill_port` at `:102` | Kill only listeners that descend from this dev.sh, or skip pids whose cwd is outside the project |
| dev.sh's start SIGKILLs whatever listens on :8400, the agent's daemon included, then pkills every `prep.cli serve`, `prep serve`, `prep mcp` and `daemon_watchdog.sh` on the Mac. With the agent loaded, the agent's respawned daemon usually wins the port afterwards (see decision 2) | `scripts/dev.sh:220`, `:232-235`, comment at `:262-266` | Scope the patterns to this checkout, or warn and ask |
| `dev.sh --kill` SIGKILLs the agent's daemon, which the agent replaces about 2 s later, so `--kill` neither stops :8400 nor lets the daemon shut down cleanly | `scripts/dev.sh:337-338` | Detect the loaded agent and point to `install_launchagent.sh --unload`; send TERM and wait before `kill -9` |
| The installer run from a worktree roots the agent there; once the worktree is deleted every spawn exits 126 into the crash pause. An earlier install was rooted in `.claude/worktrees/mcp-client-reconnect-a86289`: the live check found 36 "Operation not permitted" lines naming that worktree's `daemon_watchdog.sh` in the agent's `launchagent.log.1`. The 13:43Z install rotated that file away, so the record is now only in `check-live-install-2026-12-09_wf_ec7deb88-997.json` | `scripts/install_launchagent.sh` (`PROJECT_ROOT` default) | Refuse, or require `--force`, outside the main worktree; print the root in the install output and `--status` |
| At login, if `/Volumes/4TB-BAD` mounts after the agent starts, each spawn fails as a fast crash and the agent pauses for up to 3600 s | `scripts/launchagent_bootstrap.sh` (spawn path) | Wait for `PROJECT_ROOT` and the Python binary without counting a crash |
| A routine restart of dev.sh's daemon can hand :8400 to the agent: a daemon that is closing counts as "free" for the agent's two-checks rule | `scripts/daemon_supervisor_lib.sh`, `sup_daemon_pid` (about line 415) | Do not count a closing daemon as free |
| A daemon in late shutdown counts as "starting": a misleading log line and one extra poll before a takeover | `daemon_supervisor_lib.sh` about line 373 | Remember the pid that served before the port went free |
| `history.log` can name a dead holder pid for hours, because a held-to-held change is not logged | `daemon_supervisor_lib.sh` about line 721 | Log a holder change |
| The `a8fe75a1` watchdog can go on without the spawn lock in one interleaving with the current agent | `a8fe75a1`'s lib | Fixed in the current lib; ends when dev.sh restarts |

### Left from the supervisor check rounds

From the "Left" section of `daemon-port-fight-fix.md`, not fixed:

- A crash pause does not notice a code fix (L3). The documented remedy is the stop file, described in the patch and the bootstrap header.
- The startup grace is per shell, so a restarted supervisor waits again (R3).
- A daemon that never binds or hangs is not recovered (R10, L4). Needs a design.
- Two supervisors that both find the spawn lock unusable can both spawn (R1, part 2).
- `troubleshoot.sh up` still races a loaded agent (R6, part).
- The agent's cleanup does not wait for its daemon. With `AbandonProcessGroup` unset, launchd reaps the agent's process group when the agent exits, so a bootout cuts the daemon off mid-shutdown (N17, N21). The tested fix: in `cleanup()`, poll `kill -0 $CHILD_PID` for up to 12 s before quitting, inside ExitTimeOut 20.
- The round-3 check's minor items N1-N6, N10, N12-N14, N16, N18-N20 and N22, which no round fixed. Their only full record is the `wf_c142fdad-dad` journal; the scratch list was lost in a reboot. Besides the second-Ctrl-C hazard in decision 2, two matter for new work: a dev.sh test that calls `cleanup_all` or `set_traps` without `_dev_ports` would SIGKILL the live dashboard and Storybook servers, and the dev.sh test guard (`GUARD_STUB`, `tests/test_daemon_supervisors.py:1878`) lets `pkill -lf`, `pkill -if`, `killall` and `kill $(pgrep ...)` through to real processes. No test covers the installer's EXIT-trap cleanup on an early exit other than plutil.
- From the round-4 check (`wf_ecc6aae4-6e8`), none fixed:
  - The matcher's file-exists rule misses daemon paths that `ps` prints differently (non-ASCII under the agent's C locale, double spaces, a deleted venv); none occurs on this Mac.
  - `troubleshoot.sh`'s TERM wait counts zombies as alive.
  - A dual-stack `[::]` daemon that binds mid-check is logged "IPv6 only?" for one poll.
  - The "taken a poll later" comment and commit text say one poll; the delay is two.
  - `troubleshoot.sh restart` and `up` can start a second daemon beside a by-hand `uvicorn prep.server:app` (no `--reload`) that is still starting, because uvicorn defers TERM until startup ends.
  - Two sub-branches of the round-3 fixes, and `troubleshoot.sh`'s survive-TERM path, have no tests.

### Live-daemon test guard

The guard (branch `claude/clever-bhabha-b43060`) makes `tests/conftest.py` refuse socket connects to loopback :8400 and :8477 and fail the test at teardown, with an opt-out marker `@pytest.mark.live_daemon` and an `mcp_daemon_down` fixture. The check (`wf_cc722260-1b2`) found it catches every earlier leak, including the 4 auto-register POSTs, and found these gaps, all minor:

- uvloop and HTTP proxies bypass the patched `socket.connect`.
- A raw `socket.connect` to a loopback spelling the guard does not parse reaches the port: `('', 8400)`, `('0', 8400)`, `('127.1', 8400)`, `('2130706433', 8400)`, `('0x7f000001', 8400)`, an `/etc/hosts` alias of 127.0.0.1, `socket.gethostname()`, or a `bytearray` host; likewise `connect_ex` with `''` or `'127.1'`, and `_socket.socket().connect`. `_is_loopback_host` (`tests/conftest.py:77-89` on the branch) knows only `localhost` and canonical IP strings. `socket.create_connection`, `httpx.Client` and asyncio's default loop resolve the name first, so they are refused. No current test uses these routes. Fix: after the port check, resolve a host that is not an IP literal with `socket.getaddrinfo`.
- Reporting gaps (the connect itself is still refused in each case): a refusal swallowed in a session fixture's teardown, in a thread the last test left running, or at import under `--collect-only` is never reported, and the run exits 0. A refusal from a leftover thread or from a module fixture's teardown fails the next, innocent test under that test's id. An unswallowed refusal in a module fixture's setup is reported twice. There is no `pytest_sessionfinish` hook.
- `pytest_unconfigure` (`tests/conftest.py:192-194` on the branch) restores the real `connect` while threads that tests started may still run, so a late connect from one of them reaches :8400 unrefused.
- `tests/test_live_daemon_guard.py` reaches the real ports if conftest is not loaded (`--noconftest`), and an `xfail` test can swallow a refusal.
- Test quality. `mcp_daemon_down` is applied module-wide in `test_mcp_server.py`, `test_prep_hi.py`, `test_verbose_plumbing.py` and `test_prep_search_locate_fallback.py`, so a future unmocked MCPServer call there becomes a `DaemonUnavailableError` that `_require_served` and `_get_project_name` swallow, and passes silently instead of failing at teardown. The guard's own tests never check the "Called from:" report, and `test_marker_does_not_outlive_its_test` is vacuous. Two comments are stale: `test_phase151_pointer_profile.py` names the wrong leftover calls (they are the atlas GETs), and `src/prep/mcp_server.py:7-8` still says tests patch `prep.mcp_server.Path`.

Older than the guard: `_prep_server` in `tests/test_daemon_shutdown.py` (about line 483) does not set `PREP_DAEMON_URL` for its `prep serve` child, so the child's `/mcp/sse` sessions would send daemon calls to the default `http://127.0.0.1:8400`, and the guard cannot see into a subprocess. It is latent: the test only opens `/mcp/sse` and posts nothing. Fix: add `"PREP_DAEMON_URL": f"http://127.0.0.1:{port}"` to the child's env. No test covers auto-registration's "already registered" skip (`src/prep/mcp/server.py:682`).

The guard session's own notes are `test-live-daemon-guard.md` in the notes folder.

### Phase 154 plan tasks

Ticked in `10_IMPLEMENTATION_PLAN.md`: 0.9-0.11, 1.1-1.3, 2.3-2.5. Of the rest, these come up first:

- 0.2-0.8, the rest of WP0, which the plan's Milestone 1 lists first ("WP0 in full"). C1's fix is `c3f74e66`, already on `main`; task 0.1 says not to redo it. Still open: Q29 and C1's regression tests (0.2, 0.3), the swarm wrapper's error split (0.4), M16's output budgets (0.5), the F821 baseline (0.6; `ruff check --no-cache --isolated --select F821 src/prep` finds 18 on `main`), CI collecting the suite (0.7) and the static gate (0.8).
- 2.1, parser-version stamps. Without them, H1's import-graph fix reaches a stored graph only when that project happens to be re-parsed. SourcePrep's own graph (`.sourceprep/trace_edges.jsonl`, rebuilt 2026-12-08 03:48 local) has all 17 `imports` edges into `src/prep/core/llm_client.py`, where the pre-H1 graph had 10. Graphs of other projects not rebuilt since 2026-11-27 are still pre-H1; check a project's `trace_edges.jsonl` date before assuming either way.
- 0.12 and 0.13, waiting on Q128 and Q129.
- 1.4, the dashboard dev server on loopback. The code is done but the task is not ticked: `f9a4e10e` and `2dd4224f` (2026-11-17) dropped `--host` from `dev.sh` and made `vite.config.ts` bind `PREP_DASHBOARD_HOST || '127.0.0.1'` with `cors: false`. The plan's text for 1.4 predates that. What is left: `.claude/launch.json` still passes `--host`, because `a34f8790` restored it to keep the file out of the Phase 154 merge, so `tests/test_dashboard_dev_server_security.py::test_launch_json_keeps_the_dev_server_on_loopback` is a strict xfail. The main checkout has an uncommitted rewrite of `.claude/launch.json` from another session. Drop `--host` once that rewrite is committed, then remove the xfail marker. Q138 (which port) is a maintainer decision and only touches CLAUDE.md now.
- 1.5-1.12: C3 layers 3 to 7 (files at rest, key hygiene, no secrets in GET responses, proxy hardening, a per-install token and its clients, then `warn` for one release before `enforce`), plus 1.7, the interim fix for L21 (the pre-edit hook takes its daemon URL from the repository).
- 4A.1-4A.6, H2: Claude Code setup points at `.claude/mcp.json` with a `servers` key, which Claude Code never reads.
- 4G.1 (M13, the LaunchAgent's `KeepAlive`) describes the installer as it was before the supervisor rewrite. Re-read it against `main` before working on it.

The rest of WP0-WP8 is in the plan.

## Next steps

1. Read this file, then `daemon-port-fight-fix.md` in the notes folder (its status lines are older than this file). Call `prep` for orientation.
2. Read the live state with the commands below. Do not change it.
3. Put the decisions above to Eric. Do not act on any of them first.
4. For code work on the supervisors or the installer, branch from `main` and run the supervisor tests as shown below. The side session `local_de0f1f4e-a7f6-47f4-b183-16a37351bda2` has the context for the installer issues.
5. Reinstall the agent only with Eric's go-ahead, using the procedure below.

### Checking the live state

All read-only. The agent's state:

```bash
launchctl print gui/$(id -u)/com.magneticanomaly.sourceprep.daemon | awk '/^\t(state|pid|runs|exit timeout|spawn type) =/'
```

Who serves :8400, walking up from the listener to its watchdog and dev.sh, plus the agent, with priorities:

```bash
D=$(lsof -tnP -iTCP:8400 -sTCP:LISTEN); W=$(ps -o ppid= -p "$D" | tr -d ' '); S=$(ps -o ppid= -p "$W" | tr -d ' '); A=$(launchctl list | awk '$3=="com.magneticanomaly.sourceprep.daemon"{print $1}'); ps -o pid,ppid,pgid,pri,lstart,command -p "$S,$W,$D,$A"
```

For reinstall precondition 2, the daemon's PPID must be dev.sh's watchdog (61970 when this was written), not the agent's pid.

```bash
tail -5 ~/.local/share/sourceprep/launchagent/history.log
```

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8400/health
```

### Running the supervisor tests

`main` has no suite guard against :8400 until the guard branch merges. Every check in this work ran the tests with a small pytest plugin that refuses the test process's own connects to ports 8400 and 8477 and prints "LIVEGUARD refused connects: N" at the end. A copy is `liveguard.py` in the notes folder. Copy it to your scratch directory, then from a worktree on a branch of `main`:

```bash
PYTHONPATH=<your scratch dir> /Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/bin/pytest -p liveguard tests/test_daemon_supervisors.py tests/test_daemon_host_origin_security.py -q
```

Check that the count is 0. The plugin does not cover the bash scripts the tests start; those rely on free ports. The two files took about 6 minutes (335 s) at load 10-20. The port-fight rounds also ran `tests/test_mcp_reconnect_resilience.py` and `tests/test_daemon_shutdown.py` (four files, 168 tests, about 6 minutes at load 15-44). The installer tests use a stub `launchctl` and a temporary HOME. Those that reach the port probe use free ports, except the plutil test (see "Installer, after `0b9e42d0`"). Read a test's setup before running it on its own.

### Reinstalling the agent

Only with Eric's go-ahead. The check of `0b9e42d0` judged a reinstall safe when these hold, so check them right before:

1. The supervisor scripts in the main checkout are unchanged: `git -C /Volumes/4TB-BAD/HumanAI/CoDRAG status --porcelain -- scripts/` shows none of `install_launchagent.sh`, `launchagent_bootstrap.sh`, `daemon_supervisor_lib.sh` or `dev_origins.sh`. The install copies `launchagent_bootstrap.sh` and `daemon_supervisor_lib.sh` into `~/.local/share/sourceprep/launchagent/` and writes `dev_origins.sh`'s origin list into the plist's `PREP_DEV_ORIGINS`, so an edit to any of them reaches the agent.
2. The :8400 listener is a child of dev.sh's watchdog, not of the agent. If the agent owns the daemon, the bootout stops it, and MCP clients have no daemon for 10-40 s.
3. `env | grep ^PREP_` prints nothing, and `/Volumes/4TB-BAD/HumanAI/CoDRAG/scripts/install_launchagent.sh --print-plist | diff - ~/Library/LaunchAgents/com.magneticanomaly.sourceprep.daemon.plist` shows only the changes you intend (it printed nothing on 2026-12-09). Use the main checkout's path: run from a worktree, the script renders that worktree as the root.
4. It runs as Eric's own user without `sudo`, from Terminal or an unsandboxed agent shell (this session ran both 2026-12-09 installs from its shell tool). Nobody presses Ctrl-C or closes the terminal until the script exits: between the bootout and the bootstrap it prints nothing for up to the old agent's exit timeout plus 15 s (35 s today), and an interrupt there leaves no agent loaded.

Then, from the main checkout:

```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG && scripts/install_launchagent.sh
```

Expect about 1-2 s of no output (up to 35 s if launchd is slow to drop the old agent), then two lines and exit code 0: "installed: daemon listening on :8400 (label com.magneticanomaly.sourceprep.daemon)" and "bootstrap: /Users/ericbintner/.local/share/sourceprep/launchagent/launchagent_bootstrap.sh". A "launchctl bootstrap failed (rc 5)" line followed by those two lines means the retry worked. Treat any non-zero exit as a failure and follow its message, whatever the wording: "error: this install did not load the agent ..." means launchd still had a service under the label; "installed: agent loaded, but port :8400 not up after 90s" exits 1; "error: the new plist ... is not valid; any loaded agent was left alone" means the old agent is still loaded. Then run `scripts/install_launchagent.sh --status`.

After a good install, `launchctl print` shows a new pid with runs = 1, and `history.log` gains "shutting down, killing child PID ?", "started pid=<new> ..." and the stand-by line naming dev.sh's daemon.

## Evidence

- Notes folder: `/Users/ericbintner/Library/Application Support/Claude/side-session-notes/local_b398ca80-fea3-47f8-b015-0854d97a0fcc/`
  - `daemon-port-fight-fix.md`: every supervisor change by round, the tests, what is left. Its status lines are older than this file.
  - `claude-md-port-fight-2026-12-03.patch`: the CLAUDE.md text, `git apply` from the repo root.
  - `test-live-daemon-guard.md`: the guard branch.
  - `check-live-install-2026-12-09_wf_ec7deb88-997.json`: every finding and verdict of the live install check.
  - `check-installer-fix-0b9e42d0_wf_2b8439e3-898.json`: the same for the check of `0b9e42d0`.
  - `launchd-log-2026-12-09T0052Z-failed-bootstrap.txt`: launchd's log of the failed first bootstrap. Those lines have since rotated out of the unified log.
  - `liveguard.py`: the pytest plugin described under "Running the supervisor tests".
- The fix-50 session's notes: `/Users/ericbintner/Library/Application Support/Claude/side-session-notes/local_778eb4a9-8531-4eb4-9caa-71f7e2cc0b64/test-suite-green-2026-12-04.md`.
- Workflow runs, under `/Users/ericbintner/.claude/projects/-Volumes-4TB-BAD-HumanAI-CoDRAG--claude-worktrees-pensive-mahavira-cf2a5d/f03d416c-f235-4d4b-b4a3-8e3844925c15/subagents/workflows/<run id>/`. `journal.jsonl` has one `started` line (label, agent id) and one `result` line (findings) per agent; each agent's prompt and transcript is in `agent-<agent id>.jsonl` in the same folder.
  - `wf_c142fdad-dad`: round-3 check of `49941893`.
  - `wf_ecc6aae4-6e8`: round-4 check of `7f2d892f`.
  - `wf_cc722260-1b2`: check of the test guard.
  - `wf_ec7deb88-997`: live check of the `a78e9563` install.
  - `wf_2b8439e3-898`: check of `0b9e42d0`.
  - `wf_0aead662-b36`: fact-check of this file.
- `prep_observe` notes on `scripts/install_launchagent.sh`: `bb04b0a9955f` (the race) and `86c8e75b4e86` (its fix and the open issues).
- Sessions:
  - `local_de0f1f4e-a7f6-47f4-b183-16a37351bda2`, "Stop the launchagent crash-looping beside dev.sh": the supervisor and installer work.
  - `local_778eb4a9-8531-4eb4-9caa-71f7e2cc0b64`, "Stop unit tests from reaching the live :8400 daemon": the guard.
  - `local_a874ff2e-6454-4366-91e8-f0a9a6483220`, "Fix ~50 pre-existing test suite failures": the fix-50 branch.
  - `local_b398ca80-fea3-47f8-b015-0854d97a0fcc`, "Claude Code review and MCP improvements": the session that wrote this file.
