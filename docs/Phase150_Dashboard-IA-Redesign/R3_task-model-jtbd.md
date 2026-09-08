# R3 — Task Model / Jobs To Be Done

**Needs:** repo access (source, `docs/`, git history). No web required.
**Output:** `R3_FINDINGS_task-model.md` in this directory.
**Runs in parallel with:** R1, R2, R4–R6.
**Read first:** [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md) and
[`00b_EVIDENCE_hand-tuned-layout.md`](00b_EVIDENCE_hand-tuned-layout.md).

> **Decided 2026-09-04 — do not re-open.** Free-form drag-and-drop
> arrangement and per-user layout persistence are **removed**. Compact is
> **a small window shape for the desktop app** carrying a reduced
> information set. See the README decision log.

---

## 1. Research question

**What questions does a person actually open the SourcePrep dashboard to
answer — in what order, how often, and how urgently?**

The output is a ranked task model that the layout can be *derived from*,
rather than a layout justified after the fact.

## 2. Why it matters

This is the brief that decides whether Phase 150 produces a real
redesign or a rearrangement. Every other brief describes what exists
(R2, R5, R6), what others do (R1), or how to build it (R4). R3 is the
only one that asks what the thing is *for*.

The current dashboard's hierarchy is an accident of chronology: panels
were added in Phase order (the census in evidence §1 reads as a
changelog — Phase 29 atlas, 43 audit, 52 spaghetti, 57 goalposts, 59
roadmap, 63 opportunities, 71 architecture, 74 concepts), and
`DEFAULT_LAYOUT` positions reflect when each arrived, not how much it
matters. A task model replaces "when was this built" with "how often is
this needed" as the ordering principle.

Concretely: **Search — the product's headline capability — is
`visible: false` by default**, split across four hidden panels, while
`Process Logs` ships visible. No task model would produce that. Its
existence is evidence that no task model was applied.

## 3. What is already known

- The 29-panel census and which ship by default (evidence §1).
- The search flow is four hidden panels.
- Compact is defined as answering "is it fresh, is it running, is
  anything broken" (README decision log). **Treat that as a hypothesis
  to test, not a given.** If the evidence says the monitor questions are
  different, say so — that decision is revisable.

## 4. Lines of inquiry

### 4.1 Evidence sources, in rough order of reliability

1. **Dogfooding records.** `docs/Phase136_Dogfood-fixes/`,
   `docs/Phase145_Pipeline-UI-Reliability/` (especially the `FINDING_*`
   files), `docs/Phase149_Process-Artifact-Dogfood/`. These record
   real sessions where someone needed to know something and the UI did
   or didn't tell them. This is the closest thing to observed usage.
2. **UAT / smoke artifacts.** `tools/playwright_smoke.py` and the
   `uat-orchestrator` / `playwright-smoke` skills encode what someone
   thought was worth asserting — a proxy for what matters.
3. **Git history of the panel registry.** For each panel, find the
   commit that added it and read the message and surrounding phase doc.
   The *stated* reason a panel was added is a task claim.
4. **The MCP tool surface.** `src/prep/mcp_tools.py` and the
   `AGENTS.md` tool table define the questions the product answers *for
   an agent*. The dashboard answers questions for a *human*. Where they
   diverge is interesting: the human tasks may be mostly
   "is the thing that feeds my agent healthy?"
5. **Marketing claims.** `websites/apps/marketing` states what the
   product promises. A promise the dashboard cannot service is a gap.
6. **Support/FAQ/troubleshooting.** `docs/TROUBLESHOOTING.md` and the
   support app — what goes wrong tells you what people need to see.

### 4.2 Build the task list

For each task, capture:

| Field | Notes |
|---|---|
| Question | In the user's words, not ours. "Did my last edit get indexed?" not "check watcher staleness delta." |
| Trigger | What causes someone to ask it |
| Frequency | Per-session / daily / weekly / rare / once |
| Urgency | Ambient glance / deliberate check / incident |
| Currently answered by | Panel id(s), or "not answered" |
| Answer quality today | Direct / requires interpretation / requires cross-panel synthesis / wrong |
| Time-to-answer | Glance / scroll / click / multi-step |

The `Answer quality` column is where the contradiction in evidence §3.2
shows up as a task failure rather than a rendering bug: a user asking
"is my index fresh?" gets two adjacent, opposite answers.

### 4.3 Segment by mode, not by user type

Resist persona invention. Segment by **situation**, which is
observable:

- **First run** — no index, nothing built. What must be answerable?
  (Note: evidence §8 flags that cold start was never observed. If you
  can produce it safely against a scratch project, do; otherwise mark
  it inferred.)
- **Steady state** — index built, agent using it, user mostly not
  looking. This is the Compact case.
- **Active build** — pipeline running, user watching. Note this is the
  situation the *current* default layout is optimised for.
- **Investigation** — "why did my agent get bad context?" This is the
  explore case and is currently served by hidden panels.
- **Incident** — something is stuck, failed, or contradictory. Phase 145's
  findings are a rich source here.
- **Configuration** — rare, deliberate, mostly already in Settings.

For each mode: which tasks are live, and what is the minimum set of
things that must be on screen?

### 4.4 The frequency × urgency matrix

Place every task. The intended output is a defensible claim about what
belongs on a monitor surface (high frequency, low deliberation) versus
an explore surface (low frequency, high deliberation) versus settings
(rare, deliberate). Call out anything that lands awkwardly — those are
the genuinely hard placement decisions and `D1` needs them named.

### 4.5 The question only R3 can settle: does the dashboard need search?

**Read `00b` §3.3 first.** An earlier version of this brief asked whether
dashboard search had been "evaluated and rejected". It had not. Eric has
confirmed the four search panels are unfinished work never prepared for
users, so their hidden state is **not evidence in either direction** —
do not treat it as such.

The live question is forward-looking:

> Should the redesigned dashboard have search at all — built properly
> this time — or is search the MCP surface's job, with the dashboard
> existing to monitor the thing that feeds the agent?

Discriminating evidence to look for:

- Does any dogfood note, commit message, support doc or marketing page
  describe a **human** searching from the dashboard, as opposed to an
  agent calling `prep_search`?
- Is the dashboard's search functionally equivalent to `prep_search`, or
  a weaker reimplementation? Compare the code paths.
- If a user already has an agent wired to MCP, what concrete situation
  drives them to a search box in the dashboard? Name it, or conclude
  there isn't one.
- Is there a *different* search need — over the atlas, concepts, or
  audit findings rather than the code — that the half-built panels were
  simply the wrong shape for?

State your verdict plainly, with confidence, and say what would change
your mind. **"Yes, but a different search than the one that was
half-built" is a legitimate and possibly correct answer.**

### 4.6 Test the Compact hypothesis

The README asserts Compact answers three questions: fresh / running /
broken. Test that against your task list:

Note Compact is now defined as a **small desktop-app window**, so its
budget is a real constraint: perhaps 6–10 items total.

- Are those actually the top-3 by frequency?
- Is there a fourth that belongs (e.g. "is my agent connected?",
  "what is it working on right now?")?
- Is one of the three actually rare?

A finding that contradicts the stated definition is a **valuable**
result, not a problem. Say so plainly.

## 5. Deliverable

`R3_FINDINGS_task-model.md`:

1. **Search verdict** (§4.5) — (A) or (B), with reasoning. This is
   listed first deliberately: it is the finding most likely to change
   the design.
2. **The ranked task list** (§4.2), ordered by frequency × urgency.
3. **Mode matrix** (§4.3) — task × situation, with the minimum on-screen
   set per mode.
4. **Frequency × urgency plot** (§4.4), with the monitor / explore /
   settings partition drawn on it and the awkward cases named.
5. **Compact hypothesis verdict** (§4.6) — confirmed, amended, or
   rejected, with reasoning, plus the ranked item list that fits a small
   window.
6. **Unanswered questions** — tasks the product should serve and
   currently cannot at all. These are feature gaps, not layout gaps;
   flag them clearly so `D1` does not try to lay out something that
   doesn't exist.
7. **Evidence provenance** — for each task, where the claim came from,
   and whether it is observed, stated, or inferred. Be honest about how
   much is inference; we have no telemetry.

## 6. Out of scope

- Layout, wireframes, panel placement. Produce the model; `D1` designs.
- Inventing personas, or user research with actual humans.
- The MCP/agent-facing surface — study it as evidence, but the
  deliverable is about the human dashboard.

## 7. Quality bar

Every task must be traceable to a source. "Users probably want to see X"
is not a finding unless you can point at a dogfood note, a commit
message, a support doc, or a marketing promise. Where you are inferring,
label it — inference is allowed and expected, but it must be visible so
`D1` can weight it correctly.
