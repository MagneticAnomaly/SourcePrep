# Pre-Embed Secret Scan

**Status:** implemented on `feat/pre-embed-secret-scan`
**Closes:** the follow-up row in the Phase 151 secrets gate ("SourcePrep adds pre-embed detection")
**Related:** `.handoff/HANDOFF-HALBERT-FEEDBACK-SYNTHESIS-2026-09-07.md` (Addendum v2 §2)

---

## The gap

`detect_secrets` has existed for a while, but it runs in only two places:

1. The LLM-enrichment path, and only when an admin policy supplies redaction
   patterns. That list is empty by default.
2. A security-health check that samples the first fifty indexed documents and
   emits a warning.

Nothing scans content on its way into the embedding index. A credential in an
indexed file is embedded verbatim, stored in `documents.json`, and returned by
search. For a host-scope project, whose indexed content is a machine's own
configuration, that turns the search tool into a credential lookup.

Redacting at query time does not fix this. By the time a query runs, the vector
has already been built from the secret and the stored chunk still holds it. The
only place the problem is solvable is before the chunk is embedded and stored.

## Modes

Set per project in `.sourceprep/team_config.json`:

```json
{
  "format_version": 1,
  "admin_policy": {
    "data": {
      "index_secret_scan": "skip"
    }
  }
}
```

| Mode | Behavior |
|---|---|
| `off` | Default. Nothing is scanned. This is today's behavior for every project that has not opted in. |
| `redact` | Matches are replaced with `[REDACTED-SECRET]`. The chunk is still indexed, so the surrounding code stays searchable. |
| `skip` | The chunk is dropped. No vector, no stored text, no search hit. |

An unrecognized value is treated as `skip` and logged as an error. A typo in a
security setting must not silently turn the control off.

Use `skip` where a false negative is worse than a hole in the index, which is
the case for a host tree. Use `redact` where searchability matters more, which
is usually a code repository.

## Where it runs

Three paths in `CodeIndex.build` produce a stored document, and all three are
scanned:

| Path | Note |
|---|---|
| Truncated large-file summary | The whole summary is one chunk |
| File synopsis meta chunk | Scanned because it is *derived* from file content, so it can carry a secret out of a chunk that was itself dropped |
| Main chunk loop | The common case |
| Knowledge index documents | Derived summaries; scanned as one pass before the embed loop, so all three sources (augmented, epistemic, modules) are covered |

`_format_chunk_for_embedding` takes a content override so the redacted text is
what gets embedded, not the original. Without it, `redact` mode would store
clean text while the vector still encoded the secret.

The mode is resolved once per build from the project root, so a project that
has not opted in pays one file check for the whole build.

## Audit trail

A build that matched records a single `secret_detected` audit event naming the
files and the number of chunks dropped, and logs a warning. It is per build
rather than per chunk because a scan over a config tree can match in many
chunks of one file. A silent drop is indistinguishable from a bug without a
record of it.

## Scope and limits

- **Pattern-based, so it is not complete.** It catches well-known credential
  shapes: cloud access keys, provider tokens, private key headers, web tokens,
  and `key = "value"` assignments. A password in an unusual format will pass.
  The staging filter is still the primary boundary; this is defense in depth.
- **False positives cost index coverage.** In `skip` mode a matching chunk is
  gone from search entirely. Test fixtures holding sample keys are the common
  case, which is why the default is `off` and why `redact` exists.
- **Both embedding indexes are covered.** The code index scans raw file text
  in `CodeIndex.build`; the knowledge index scans the derived summaries it
  embeds (`trace_augmented.jsonl`, epistemic notes, module descriptions) in
  `KnowledgeIndex.build`, resolving the mode from the project root the build
  manager hands it. Concepts, observations and atlas artifacts are written by
  other stages and are not scanned.
- **Existing indexes are not rescanned.** The scan applies at build time, so a
  project that already indexed a secret must be rebuilt to clear it.

## Tests

`tests/test_index_secret_scan.py` covers the mode behaviors, policy parsing and
resolution, and drives real index builds over a file holding a fake credential
in each mode. One test deliberately pins the default-off behavior by asserting
the secret **is** stored, so the exposure cannot be quietly closed and reopened.
