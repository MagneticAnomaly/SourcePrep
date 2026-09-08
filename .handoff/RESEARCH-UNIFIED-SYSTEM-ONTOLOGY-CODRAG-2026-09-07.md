# RESEARCH: Unified System Ontology — CoDRAG (SourcePrep) Perspective

**Date:** 2026-09-07
**Author:** SourcePrep engineering session (foundational codebase research)
**Status:** Foundational research complete, deeper research requested
**Related:**
- `/Volumes/4TB-BAD/Halbert/.handoff/RESEARCH-UNIFIED-SYSTEM-ONTOLOGY-2026-09-07.md` — Halbert's side of the same question
- `/Volumes/4TB-BAD/HumanAI/CoDRAG/.handoff/HANDOFF-HALBERT-FEEDBACK-SYNTHESIS-2026-09-07.md` — validation of Halbert's SourcePrep review (contains the architecture answers)

---

## 0. The Question (as posed to both sides)

> We understand an OS pretty easily because it tends to follow very specific
> patterns, but a codebase is more freeform. This is the real divide between
> how a codebase uses SourcePrep and how Halbert would use SourcePrep. We need
> some "glue" to modularize this properly. We have an OS, and we have a
> thousand config files of various importance and various levels of use — some
> never touched, some changed often. Halbert claims to have built a config
> registry but I suspect it's incomplete or could be far more robust — but
> SourcePrep probably should be part of this ingestion system.

This document is the SourcePrep team's response. It records what the codebase
research found about SourcePrep's current architecture, where it can serve as
the "glue," where it cannot, and what research is needed before implementation.

---

## 1. The Ontological Divide — Confirmed and Refined

Halbert's research document (Section 1) frames the divide correctly: an OS
follows rigid, documented patterns (filesystem hierarchy, process model,
service management schema), while a codebase is freeform (arbitrary structure,
implicit dependencies, emergent architecture). SourcePrep was built to
synthesize structure from the freeform world.

The foundational research confirms this and adds a critical nuance:

### 1.1 The three layers and their structure levels

| Layer | Structure level | SourcePrep support today |
|-------|----------------|--------------------------|
| **OS state (discoveries)** | Fully structured — standardized schemas (systemd units, launchd plists, IOKit registry) | None — discoveries are not in SourcePrep's graph |
| **Config files** | Partially structured — ini/yaml/plist have syntax schemas, but key semantics and service mappings are freeform | Partial — config files become file nodes and get embedded/chunked, but produce no structural edges (no tree-sitter grammars for config formats). A config-only project has `node_count > 0, edge_count == 0` and is flagged as `degraded` |
| **Code** | Freeform — arbitrary structure, implicit dependencies, emergent architecture | Full — tree-sitter parsing, import tracing, module synthesis, hub detection, cycle detection, concept extraction |

The config layer is the ontological pivot. It has enough structure for parsing
(ini/yaml/plist syntax) but not enough for automatic dependency extraction
(which service does this config control? which discovery does it produce?).
This is the "partially freeform" problem that Halbert's research identifies as
R8.

### 1.2 What "glue" means from SourcePrep's side

The user asks for "glue" to connect the three layers. From SourcePrep's
perspective, the glue has two components:

1. **Graph glue** — edges that connect nodes across layers (discovery ->
   config -> code). SourcePrep has a trace graph with an external edges API,
   but it is file-anchored and single-project. See Section 2.

2. **Ingestion glue** — a pipeline that feeds all three layers into a unified
   index. SourcePrep has a build pipeline (walker -> parser -> graph builder ->
   embedder -> enricher), but it is designed for code, not for OS state or
   config files. See Section 3.

---

## 2. Graph Glue — What SourcePrep's Architecture Can and Cannot Do

### 2.1 Current architecture constraints (from foundational research)

The foundational research (documented in the validation section of
HANDOFF-HALBERT-FEEDBACK-SYNTHESIS-2026-09-07.md) established four hard
constraints:

**Constraint 1: No cross-project edges.**
Node IDs carry no project namespace (`src/prep/core/ids.py:22-31`). All
ingestion and query APIs require a single `project_id`. The
`ingest_external_edges` endpoint validates that source/target nodes exist in
the loaded `TraceIndex` (`src/prep/api/routers/trace_routes/query.py:677-682`),
which only contains nodes for one project. If Halbert has a "halbert-code"
project and a "halbert-host" project, a node in one cannot reference a node in
the other.

**Constraint 2: File-anchoring is fundamental.**
`TraceNode` requires `file_path: str` for every node
(`src/prep/core/trace/models.py:43-62`). Non-file concepts are represented as
`external_module` with `file_path=""` (`src/prep/core/trace/builder.py:193-201`).
There is no "runtime state" or "discovery" node kind. Discoveries (running
services, network interfaces) are not files and have no natural file_path.

**Constraint 3: Config files produce no structural edges.**
The Rust parser only dispatches to tree-sitter for Python, TypeScript,
JavaScript, Go, Rust, Java, C, C++, and Markdown
(`engine/crates/prep-parser/src/lib.rs:187-200`). Config formats (ini, yaml,
plist, systemd units) return `UnsupportedLanguage` and produce file nodes with
no symbol graph. A config-only project is structurally degenerate.

**Constraint 4: The trace graph is not incrementally updatable.**
The embedding index is content-hash incremental
(`src/prep/core/index.py:512-535`), but the trace graph re-parses everything
on each build (`src/prep/core/trace/builder.py:263, 378-388`). The
`changed_paths` parameter exists but is not wired. For config files (few,
changing infrequently), full re-parse is acceptable. For discoveries (services
starting/stopping frequently), it is not.

### 2.2 What IS possible today (the federated path)

Despite the constraints, a federated three-layer graph IS achievable today
without SourcePrep architectural changes, using the external edges API and a
convention for non-file nodes:

1. **Config files as file nodes** — Already works. Halbert's config watcher
   stages config files into a SourcePrep project. They become file nodes and
   get embedded. No structural edges, but semantic search works.

2. **Config-to-config edges via external edges** — Already works. Halbert's
   `ConfigEdgeExtractor` extracts systemd unit dependencies, include directives,
   fstab references, and drop-in relationships. These are pushed via
   `POST /projects/{project_id}/trace/external-edges` and participate in impact
   analysis. This is the existing integration.

3. **Discovery nodes as `external_module`** — Possible with a convention.
   Discoveries can be seeded as `external_module` nodes with `file_path=""` and
   a naming convention like `discovery:service:nginx` or
   `discovery:network:en0`. The `ingest_external_edges` API would then accept
   edges between config file nodes and discovery nodes (e.g.,
   `file:/etc/nginx/nginx.conf` -> `discovery:service:nginx` with kind
   `configures`).

4. **Code nodes as file nodes** — Already works, but in a separate project.
   The constraint is that code and configs must be in the SAME SourcePrep
   project for cross-layer edges to work. This means either merging the
   "halbert-code" and "halbert-host" projects, or accepting that code-to-config
   edges are not in SourcePrep's graph.

### 2.3 What is NOT possible today (requires architectural work)

1. **Cross-project edges** — Code in one project, configs in another, edges
   between them. Would require node ID namespacing or a cross-project reference
   table. Significant architectural change.

2. **Native discovery node type** — A first-class node kind for runtime state,
   with fields for status, severity, last-seen, etc. Would require changes to
   `TraceNode` schema, the graph builder, the trace index, impact analysis, and
   audit analyzers.

3. **Config-format structural parsing** — Tree-sitter grammars for ini, yaml,
   plist, systemd units that produce section/key/value nodes and structural
   edges. Would give config files the same structural richness as code. This is
   follow-up item F4 from the template work.

4. **Live state updates** — Incremental trace graph updates when discoveries
   change (services start/stop). Would require wiring the `changed_paths`
   parameter and implementing partial graph rebuilds.

---

## 3. Ingestion Glue — The Config Registry Problem

### 3.1 The config registry is confirmed incomplete

The foundational research directly examined Halbert's config registry files:

**Linux registry** (`config/config-registry.yml`): 3 include patterns, 1
exclude pattern. Tracks `/etc/**/*.conf`, `/etc/systemd/*.service`,
`/etc/default/*`. This is very thin — it misses `/etc/systemd/system/`
(user-created units), `/etc/sysconfig/`, `/etc/modprobe.d/`, `/etc/sysctl.d/`,
`/etc/fstab`, `/etc/crontab`, `/etc/network/`, `/etc/netplan/`, `/etc/docker/`,
`/etc/nginx/`, user crontabs, and application-specific locations.

**macOS registry** (`config/config-registry.macos.yml`): ~15 include patterns.
Tracks `/etc/*.conf`, `/etc/hosts`, `/etc/ssh/*`, `/etc/pam.d/*`, launch
daemons/agents, Homebrew etc. Missing: user-level configs (`~/.config/`,
dotfiles), application configs (`~/Library/Application Support/`,
`~/Library/Preferences/`), VPN configs, container configs, Halbert's own
configs, and runtime/dynamic configs.

The user's suspicion is confirmed: the config registry is incomplete. The
Linux registry is especially thin (4 patterns total). The role-scoped
manifests (`config/scopes/*.yml`) help but inherit the base gaps.

### 3.2 What SourcePrep can contribute to the ingestion system

SourcePrep's existing capabilities that are relevant to config ingestion:

1. **Content-hash incremental embedding** — Only changed config files cost
   embedding compute. Unchanged files are reused. This makes frequent config
   watching cheap for the embedding layer.

2. **Semantic search over config content** — Even without structural edges,
   `prep_search` can find configs by meaning: "which config controls SSH
   authentication?" returns the right config file via embedding similarity.

3. **External edges for config dependencies** — The external edges API already
   accepts config-to-config edges (systemd dependencies, includes, drop-ins).
   These participate in impact analysis.

4. **Concepts for config rationale** — `prep_concepts` can store "why" a config
   is set a certain way: "PasswordAuthentication disabled because key-only
   policy adopted 2026-03." This is the WhyBrain layer.

5. **Observations for config history** — `prep_observe` can store operational
   events anchored to config files: "Updated wg0 MTU to 1420", "sda1 read error
   recurred at 03:00". These are the computer's episodic memory.

### 3.3 What SourcePrep cannot contribute today

1. **Config-format structural parsing** — No tree-sitter grammars for ini,
   yaml, plist, systemd units. Config files are embedded as plain text, not
   parsed into section/key/value nodes.

2. **Automatic config-to-service mapping** — SourcePrep cannot infer which
   service a config file controls. This requires either domain knowledge (a
   mapping table) or LLM augmentation (which SourcePrep has via the
   `INFERRED_EDGES` stage, but it is not config-aware).

3. **Importance/mutation-frequency classification** — SourcePrep has no concept
   of "this config is critical" or "this config changes often." These are
   domain-specific metadata that would need to be added as node metadata or
   concepts.

4. **Live discovery state** — SourcePrep cannot track running services, network
   interface states, or other runtime OS state. This is Halbert's discovery
   engine's job.

---

## 4. Research Questions — CoDRAG Side

The following questions need deeper research before implementation. They
complement Halbert's research questions (R1-R8) with the SourcePrep
architecture perspective.

### CR1: Single-project vs. multi-project for the unified graph

**Question:** Should Halbert merge its code, config, and knowledge docs into a
single SourcePrep project, or keep them separate and accept that cross-layer
edges only work within a project?

**Why it matters:** Constraint 1 (no cross-project edges) means the
three-layer graph requires all three layers in the same project. But code is
much larger than configs, and re-indexing code on every config change is
expensive (Constraint 4 — trace graph is not incremental).

**Research approach:**
- Assess the indexing cost of merging: if Halbert's code is ~800 files and
  configs are ~50 files, what is the re-index time for a config-only change?
- Assess whether scopes (the existing `host/` and `knowledge/` scope families)
  can be extended to include `code/` as a third scope, with per-scope build
  triggers (only rebuild the changed scope).
- Consider a "lazy code" approach: code is in the project but only re-parsed
  when code files change, not when config files change. This requires
  scope-aware build triggering, which may need pipeline changes.
- Alternative: keep projects separate and build a cross-project reference layer
  in Halbert (not in SourcePrep). This avoids SourcePrep architectural changes
  but means cross-layer queries require join logic in Halbert.

### CR2: Discovery nodes as external_module — the convention approach

**Question:** Can the `external_module` node type serve as a discovery node,
or does it need a first-class node kind?

**Why it matters:** Constraint 2 (file-anchoring) means discoveries must be
shoe-horned in as `external_module` nodes with `file_path=""`. This works for
graph connectivity but loses discovery-specific metadata (status, severity,
last-seen).

**Research approach:**
- Prototype: seed a few discovery nodes as `external_module` with a naming
  convention (`discovery:service:nginx`, `discovery:network:en0`) and push
  edges to config files. Test whether `prep_impact` and `prep_search` work
  correctly with these nodes.
- Assess what metadata is lost: `external_module` nodes have `name`,
  `file_path` (empty), and `kind`. They do not have `status`, `severity`,
  `data`, or `actions` (which Halbert's `Discovery` schema has). Can this
  metadata be stored in the edge `metadata` field or in `prep_concepts`
  instead?
- Assess whether `prep_impact`'s filtering of `ext:` nodes in its output
  (`src/prep/mcp/server.py:1811-1814`) would hide discovery nodes from blast
  radius. If so, this is a blocker for the convention approach.
- Consider a minimal SourcePrep change: add a `node_kind` field to `TraceNode`
  that can be `file`, `external_module`, or `discovery`, without changing the
  file-anchored schema. This is a smaller change than a full non-file node type.

### CR3: Config-format parsing — tree-sitter grammars vs. external edges

**Question:** Should SourcePrep add tree-sitter grammars for config formats
(ini, yaml, plist, systemd units), or should config structure remain external
(Halbert's edge extractor)?

**Why it matters:** Constraint 3 (no config structural edges) means config
files are embedded as plain text. Adding grammars would give config files
section/key/value nodes and structural edges, making `prep_impact` and
`prep_audit` work over config trees. But it is significant work (one grammar
per format) and SourcePrep would be parsing `/etc` directly, blurring the
process boundary.

**Research approach:**
- Assess the value: for the unified ontology, do we need config-internal
  structure (sections, keys, values), or do we only need config-to-config and
  config-to-discovery edges? If the latter, external edges are sufficient.
- Assess the cost: tree-sitter grammars exist for YAML and JSON (already
  supported via the JSON parser). INI, plist, and systemd unit grammars would
  need to be written or found. The systemd unit format is close enough to INI
  that a shared grammar might work.
- Assess the process boundary: if SourcePrep parses config files, it needs
  access to `/etc`. Currently Halbert stages config files into a project
  directory. Should SourcePrep parse the staged copies, or the originals?
- Consider a hybrid: SourcePrep adds YAML and JSON structural parsing (these
  grammars are easy and widely useful), while INI/plist/systemd structure
  remains external (Halbert's edge extractor handles these).

### CR4: Incremental trace graph updates for config changes

**Question:** Can the trace graph be made incrementally updatable for
config-only changes, without re-parsing code?

**Why it matters:** Constraint 4 (non-incremental trace graph) means every
config change triggers a full re-parse. For a project with 800 code files and
50 config files, this is wasteful. If code and configs are in the same project
(CR1), this becomes a significant cost.

**Research approach:**
- Assess the `changed_paths` plumbing: `TraceBuilder.build` has a
  `changed_paths` parameter (`src/prep/core/trace/builder.py:208`) that is not
  wired. What would it take to wire it? The Rust engine would need to accept a
  list of changed files and only re-parse those, merging the result with the
  existing graph.
- Assess scope-aware builds: if the project has `code/`, `host/`, and
  `knowledge/` scopes, can the build pipeline trigger a rebuild of only the
  changed scope? This requires per-scope change detection and per-scope build
  triggers.
- Assess the cost of full re-parse for Halbert's project size: if the Rust
  engine can parse 800 files in <5 seconds, full re-parse may be acceptable
  and incremental updates are not worth the complexity.

### CR5: The "partially freeform" config problem — LLM augmentation for config semantics

**Question:** Can SourcePrep's LLM augmentation (the `INFERRED_EDGES` and
concept synthesis stages) infer config-to-service mappings from config content
and location?

**Why it matters:** This is Halbert's R8 — the core ontological question.
Configs have syntax (ini/yaml/plist) but key semantics are freeform (what does
`PasswordAuthentication no` mean? which service does `/etc/nginx/nginx.conf`
control?). If SourcePrep's LLM can infer these mappings, the config layer
becomes structurally connected without a manual mapping table.

**Research approach:**
- Test the existing `INFERRED_EDGES` stage on a config-only project: given
  `/etc/nginx/nginx.conf` and `/etc/systemd/system/nginx.service`, can the LLM
  infer that the config controls the service? The stage already looks for
  "cross-language API calls" and "implicit dependencies" — does it generalize
  to config-to-service dependencies?
- Test concept synthesis on config files: given a config file's content and
  location, can the LLM extract a concept like "this config controls the nginx
  web server, which serves HTTP on port 80"?
- Assess accuracy: LLM-inferred mappings will have false positives. How to
  validate them? Halbert's discovery engine knows which services are running —
  can it validate LLM-inferred config-to-service mappings against live
  discoveries?
- Consider a curated fallback: for standard configs (systemd, sshd, nginx,
  fstab), a declarative mapping table is more reliable than LLM inference.
  For non-standard configs (application-specific yaml, dotfiles), LLM inference
  is the only option. The system should use both.

### CR6: SourcePrep as the ingestion system — what would it mean?

**Question:** The user says "SourcePrep probably should be part of this
ingestion system." What part? The whole pipeline? The graph store? The search
layer? The concept layer?

**Why it matters:** "Ingestion system" is broad. SourcePrep has multiple
layers (walker, parser, graph builder, embedder, enricher, concept store,
observation store, audit system). Each could serve a different role in the
unified ontology.

**Research approach:**
- Map each SourcePrep layer to a role in the unified ontology:
  - **Walker** -> config file discovery (but Halbert already has a config
    registry and watcher — is SourcePrep's walker redundant?)
  - **Parser** -> config structural parsing (Constraint 3 — not supported for
    config formats today)
  - **Graph builder** -> unified graph store (the "glue" — but Constraint 1
    and 2 limit this)
  - **Embedder** -> semantic search over configs and code (works today)
  - **Enricher** -> LLM augmentation for config semantics (CR5 — untested)
  - **Concept store** -> WhyBrain for config rationale (works today)
  - **Observation store** -> episodic memory for config changes (works today)
  - **Audit system** -> config drift detection, constraint violation checking
    (works for code; untested for configs)
- Identify which layers are redundant with Halbert's existing systems and
  which are additive. The likely answer: SourcePrep's walker and parser are
  redundant (Halbert has its own), but SourcePrep's embedder, concept store,
  observation store, and audit system are additive.
- Consider a "thin SourcePrep" integration: Halbert owns discovery and config
  registry; SourcePrep owns embedding, concepts, observations, and audit. The
  graph is federated (Halbert's config edges + SourcePrep's code edges +
  cross-references between them). This is Option C from Halbert's research.

---

## 5. Proposed Research Plan — CoDRAG Side

### Phase 1: Prototype the federated graph (no SourcePrep changes)

1. **Seed discovery nodes as `external_module`** — In a test SourcePrep project,
   seed 5-10 discovery nodes (`discovery:service:nginx`,
   `discovery:network:en0`, etc.) as `external_module` nodes with
   `file_path=""`. Push edges to config file nodes via the external edges API.
   Test whether `prep_impact` and `prep_search` work with these nodes.

2. **Test `prep_impact` filtering** — Verify whether `prep_impact`'s output
   filtering of `ext:` nodes (`src/prep/mcp/server.py:1811-1814`) hides
   discovery nodes from blast radius results. If it does, this is a blocker
   that needs a SourcePrep fix (allow `external_module` nodes in impact output
   when they have incoming edges from file nodes).

3. **Test LLM augmentation on configs** — Run the `INFERRED_EDGES` stage on a
   config-only project and assess whether it can infer config-to-service
   mappings. Score accuracy against known mappings.

4. **Assess single-project merge cost** — Merge Halbert's code and config
   SourcePrep projects into one. Measure re-index time for a config-only
   change. If <10 seconds, full re-parse is acceptable and CR4 is deferred.

### Phase 2: Minimal SourcePrep changes (if Phase 1 reveals blockers)

5. **Fix `prep_impact` output filtering** — If discovery nodes are hidden by
   the `ext:` filter, add a flag or node-kind check to allow
   `external_module` nodes with incoming file edges to appear in impact output.

6. **Add `node_kind` field to `TraceNode`** — If `external_module` is too
   lossy for discoveries, add a `node_kind` field (`file` /
   `external_module` / `discovery`) without changing the file-anchored schema.
   This lets discovery nodes carry their kind without requiring a full
   non-file node type.

7. **Wire `changed_paths` for incremental trace updates** — If Phase 1 shows
   full re-parse is too expensive, wire the `changed_paths` parameter in
   `TraceBuilder.build` to enable partial graph rebuilds.

### Phase 3: Config structural parsing (if Phase 1 shows external edges are insufficient)

8. **Add YAML/JSON tree-sitter parsing** — These grammars are easy and widely
   useful. They would give YAML/JSON config files section/key/value nodes.

9. **Assess INI/plist/systemd grammars** — Determine whether these are worth
   writing or whether external edges are sufficient for these formats.

### Phase 4: The unified ontology (if Phase 1-3 succeed)

10. **Build the three-layer graph for one scanner** — Take ServiceScanner as
    the prototype. Connect `ServiceScanner` (code node) -> reads ->
    `/etc/systemd/system/*.service` (config nodes) -> controls ->
    `discovery:service:nginx` (discovery node). Demonstrate a cross-layer
    query: "show me all configs that control running services, ranked by
    importance."

11. **Add importance and mutation-frequency metadata** — Add these as node
    metadata or concepts on config file nodes. Demonstrate queries that use
    them: "which configs changed recently that affect critical services?"

12. **Scale to all scanners** — Based on the Phase 1 prototype, extend the
    declarative scanner-to-config mapping to all 21 scanners.

---

## 6. What We Need From Halbert

### From the Halbert architecture team

1. **Scanner-to-config mapping audit** — For each of the 21 scanners (11 macOS
   + 10 Linux), document what OS state it discovers, what config files control
   that state, and what config files the scanner reads directly. This is
   Halbert's R1 and is the prerequisite for any three-layer graph work.

2. **Config registry gap analysis** — The comprehensive list of admin-relevant
   config files on macOS 15+ and common Linux distros, categorized by
   importance and expected mutation rate. This is Halbert's R2. The current
   registries are confirmed thin (4 patterns Linux, ~15 macOS).

3. **Discovery schema field requirements** — What metadata do discoveries need
   to carry in the unified graph? Status, severity, last-seen, data dict,
   actions? This determines whether `external_module` is sufficient or a
   `node_kind` field is needed (CR2).

4. **Declarative scanner mapping format** — The design for
   `reads_configs`/`config_to_discovery` class attributes or YAML sidecars
   (Halbert's R7). This is the implementation mechanism for populating the
   cross-layer edges.

### From a systems administration domain expert

1. **Comprehensive config file inventory** — The full set of admin-relevant
   config files on macOS 15+ and common Linux distros (Debian, RHEL, Arch,
   Alpine). This is the foundation for the config registry expansion (R2).

2. **Importance and mutation-rate classifications** — From an operator's
   perspective, what classification scheme makes sense? Critical/important/
   cosmetic? Static/slow/dynamic/volatile? This is Halbert's R3 and R4.

3. **Enterprise management tool impact** — How do MDM, Ansible, Salt, and
   similar tools affect the config landscape? Do they create configs in
   non-standard locations that the registry should track?

---

## 7. The Ontological Verdict

The user's intuition is correct: there is a real divide between the structured
OS world and the freeform code world, and the config layer sits between them.
SourcePrep was built for the freeform world and can serve as part of the glue,
but it is not a complete ingestion system for all three layers.

**What SourcePrep is today:**
- A code structural intelligence platform (parsing, graph, embeddings, concepts,
  observations, audit)
- A semantic search layer that works over any text (including config files)
- A knowledge store (concepts, observations) that is format-agnostic

**What SourcePrep is not today:**
- An OS state tracker (that is Halbert's discovery engine)
- A config file parser (no tree-sitter grammars for config formats)
- A live state monitor (trace graph is not incrementally updatable)
- A cross-project graph store (no cross-project edges)

**The cheapest viable path:**
A federated architecture where Halbert owns discovery and config registry,
SourcePrep owns embedding/concepts/observations/audit, and the two are
connected via the external edges API with discoveries seeded as
`external_module` nodes. This requires no SourcePrep architectural changes,
only a convention for discovery node naming and a prototype to verify that
`prep_impact` and `prep_search` work correctly with non-file nodes.

**The most capable path:**
A unified architecture where SourcePrep adds a `node_kind` field for
discoveries, config-format tree-sitter grammars for structural parsing, and
incremental trace graph updates. This requires SourcePrep architectural changes
but would give the unified graph the same structural richness for configs and
discoveries that it currently has for code.

The research plan (Section 5) starts with the cheapest path (Phase 1: prototype
with no changes) and escalates to the most capable path (Phase 3-4) only if the
prototype reveals blockers. This is the right sequencing — it avoids
architectural changes until we know they are necessary.

---

## 8. Relationship to Halbert's Research Questions

| Halbert's Question | CoDRAG Answer | CoDRAG Research |
|--------------------|---------------|-----------------|
| R1: Discovery-to-config mapping | This is Halbert's domain expertise. SourcePrep needs the mapping as input. | CR5 (can LLM augmentation infer it?) |
| R2: Config registry completeness | Confirmed incomplete (4 patterns Linux, ~15 macOS) | CoDRAG needs the expanded registry from Halbert |
| R3: Mutation frequency tracking | SourcePrep has no native support. Can be stored as node metadata or concepts. | CR6 (which SourcePrep layer stores this?) |
| R4: Importance classification | Same as R3 — no native support, can be metadata/concepts. | CR6 |
| R5: Graph topology (unified vs federated) | CoDRAG recommends federated (Option C) as the cheapest viable path. Unified requires architectural changes. | CR1, CR2 |
| R6: Codebase as tracked artifact | Must be in the same project for cross-layer edges (Constraint 1). | CR1 (merge cost assessment) |
| R7: Declarative scanner-to-config mapping | This is Halbert's implementation. SourcePrep consumes the edges. | No CoDRAG research needed — Halbert owns this. |
| R8: The "freeform" config problem | SourcePrep's LLM augmentation may help. Untested for config semantics. | CR5 |

---

*End of research request. Foundational research complete. Deeper research
needed on CR1-CR6 before implementation decisions.*

---

## Addendum — Halbert-side review (2026-09-08)

Full review is in `HANDOFF-HALBERT-FEEDBACK-SYNTHESIS-2026-09-07.md`
(Addendum — Halbert-side review). Effects on this document:

- **§5 Phase 1 step 1 is blocked as written.** No API creates non-file nodes
  (this doc's own Constraint 2 / Q2), and `ingest_external_edges` requires
  both endpoints to exist. Replace with **Option D**: Halbert writes each
  discovery as a small file into the synthesized `host/` tree it already
  owns. Discoveries become file nodes; no `ext:` filter change, no
  `node_kind` field. **CR2 becomes moot** unless Option D fails a concrete
  test. Stable identity + config links only in the file; volatile status
  stays in Halbert so content hashes do not churn (protects against
  Constraint 4).
- **CR5 gains a precondition.** Deterministic secret scrub before any model
  stage, host-scope model pinned local, redaction again at the MCP response
  choke point. Config-aware inference is a profile/prompt variant of
  `INFERRED_EDGES`, not a new `StageId`.
- **CR6 partially answered.** Concept and observation stores are additive as
  an *index* only; Halbert's Haloysius memory_v2 ledger is the source of
  truth and pushes file-anchored projections.
- **§1.1 correction to verify.** A host project with ingested external edges
  is not `edge_count == 0`; check whether the `degraded` health check counts
  external edges.
- **CR1 input.** Halbert's project pointer currently names a dead embedded
  id (`aaa78a44`); the live standalone project is `735a592e`. Any merge-cost
  measurement must run against `735a592e`.
