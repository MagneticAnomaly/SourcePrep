# Request to the Halbert session — Phase 151 hand-back

**Date:** 2026-09-08
**From:** SourcePrep Phase 151 (`docs/Phase151_Halbert-Feedback/`, branch `phase151-halbert`)
**To:** the Halbert architecture session
**Context:** the federated prototype is proven on our side. This doc is (a) what
you can now use, (b) what we need from you, (c) the hard gate that still stands.

---

## 1. What SourcePrep now supports (post-merge)

Both are new; wire your integration against them after this branch merges:

### 1.1 Non-file nodes — `POST /projects/{id}/trace/external-nodes`

```json
{
  "nodes": [
    {"id": "discovery:service:nginx", "name": "nginx",
     "kind": "discovery",
     "file_path": "",
     "metadata": {"status": "running", "port": 80}}
  ]
}
```

- Upsert-by-id into build-immune `trace_external_nodes.jsonl` — a trace
  rebuild does not wipe your discoveries.
- Ids that exist in the parsed `trace_nodes.jsonl` are rejected, not
  shadowed.
- **Use `kind: "discovery"`, not `external_module`.** `external_module` and
  `ext:`-prefixed ids are filtered out of MCP blast-radius output;
  `discovery` is not, so config→discovery edges render in impact.
- Free-form metadata rides on the node (your `Discovery` status/severity/
  last-seen can live there); we lose nothing by the convention.

### 1.2 Edges — existing endpoint, now usable

`POST /projects/{id}/trace/external-edges` already existed; discovery nodes
now satisfy its endpoint validation. **Edge direction matters:**
`prep_impact` traverses in-edges (what depends on this node). If you want
"editing this config shows the affected service" from impact, push
`discovery:service:nginx → file:etc/nginx/nginx.conf` with kind `depends_on`
(service depends on its config). The `file:` → `discovery:` direction is the
reverse question (what configures this service) — use the neighbors
endpoint with `edge_kinds=<your kind>`; note it defaults to imports-only.
Your `ConfigEdgeExtractor` already emits config↔config edges; this is the
same API, one more node kind.

### 1.3 Verified measurements (your CR1/CR4 questions)

- Full trace rebuild at your scale (~780 code + 50 config files): **0.09 s**
  (synthetic; even 100× heavier files stay under a second). Incremental
  trace rebuild is deferred — full re-parse on config change is fine.
- Config trees need explicit `include_globs: ["**/*"]` (or your own set) —
  code-oriented defaults skip extensionless and `.conf` files.
- Symbol search does not surface discovery nodes; `get_node`/neighbors/
  impact do. Fine for the prototype, noted for later parity work.

## 2. What we need from Halbert (research doc §6, unchanged)

1. **Scanner→config mapping audit (R1).** For each of the 21 scanners:
   what OS state it discovers, what config files control that state, what
   configs it reads directly. This is the input the cross-layer edges are
   generated from.
2. **Config registry expansion (R2).** Current registries confirmed thin:
   Linux = 4 patterns (misses `/etc/systemd/system/`, `/etc/sysctl.d/`,
   `/etc/fstab`, `/etc/nginx/`, `/etc/docker/`, user crontabs, …);
   macOS = ~15 patterns (misses `~/.config/`, `~/Library/Application
   Support/`, `~/Library/Preferences/`, VPN/container configs, Halbert's
   own configs). Deliver the expanded, categorized inventory.
3. **Discovery schema fields (CR2).** What must ride on a discovery node
   (status, severity, last-seen, data dict, actions?) so we can decide
   whether free-form `metadata` is enough or a `node_kind` field is
   justified later.
4. **Declarative scanner mapping (R7).** The `reads_configs` /
   `config_to_discovery` attributes or YAML sidecar design — the mechanism
   that populates the cross-layer edges per scanner.

## 3. Hard gate (unchanged, now verified)

`detect_secrets` does **not** run on SourcePrep's embedding path — content
that reaches the index is embedded verbatim and queryable via `prep_search`.
Until SourcePrep ships pre-embed secret detection (tracked as a Phase 151
follow-up), **Halbert's staging filter is the credential boundary**: no
`/etc/shadow`, no env files with secrets, no private keys in the staged
tree, ever. The prototype ran on a synthetic tree for exactly this reason.
Gate spec: `docs/Phase151_Halbert-Feedback/RESULTS.md` §4.

## 4. Also useful for you

- Bug 6.1 root cause was our dashboard, not your config — fixed. Your
  project's focus areas were cleared (you had none; the two stale entries
  are gone). If you re-add focus areas via the dashboard, they now stay
  project-scoped.
- The `prep_impact` MCP default is now depth 1 (direct dependents) with an
  expand hint — your review §4.4.
- The atlas cycle/hub noise you reported (doc-link "cycles", `ext:` hubs) is
  fixed; your next AGENT_CONTEXT regeneration will be clean.