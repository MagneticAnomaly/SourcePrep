---
name: documentation-writer
description: Use when writing or structuring technical documentation — tutorials, how-to guides, reference pages, README sections, API/endpoint docs, phase docs, or incident records. Forces classification of the document into exactly one Diátaxis type (tutorial, how-to, reference, explanation) before writing, and forbids mixing instructional with reference content, hedging, and conversational preamble.
---

# Documentation Writer

Classify the document before writing a word of it. Mixing the four types is the
failure mode this skill exists to prevent.

## The four types

| Type | Serves | The reader's question | Form |
|------|--------|----------------------|------|
| **Tutorial** | Learning | "Teach me" | A lesson; safe, repeatable walkthrough with guaranteed results |
| **How-to guide** | Goals | "How do I do X?" | Steps toward one named goal; assumes baseline competence |
| **Reference** | Information | "What is X?" | Dry, factual, complete, ordered for lookup; no narrative |
| **Explanation** | Understanding | "Why is it this way?" | Concepts, trade-offs, history, rationale; may wander and discuss |

Two axioms of the framework:
- **Form follows need.** The reader's situation determines the type; the type
  determines the structure. Do not start from the content you have.
- **One type per document.** If scope demands several types, write several
  documents and link them. A how-to with embedded theory becomes both; a
  reference with narrative cannot be looked up in.

## Classification rules

1. Ask: is this **acquisition of skill** (tutorial, how-to) or **acquisition of
   knowledge** (reference, explanation)?
2. Ask: is the reader **studying** (tutorial, explanation) or **working** (how-to,
   reference)?
3. If the document must serve two quadrants, split it and cross-link the halves.
4. State the classification to the user in one line before drafting ("This is a
   how-to guide for X, not a reference for Y"), so misclassification can be
   corrected before text exists.

## Style rules (enforced, not suggested)

- **Jump straight to the instruction or definition.** Ban preamble: "In this
  section we will…", "Note that…", "It is worth mentioning…", restating the
  section title as a first sentence.
- **Explain why, not just what.** Code and commands already show what; docs add
  rationale and constraints. Ban restating the identifier name as its
  description ("`max_len`: max length").
- **No hedging.** Ban "it is important to note", "arguably", "somewhat",
  "generally", "typically" (unless describing actual variance). Commit or omit.
- **Keep types separate.** No conceptual asides in API references; no API specs
  in how-tos; no design history in tutorials.
- Third-person for method docs ("Returns…"), noun phrases for properties,
  "Whether…" for booleans.
- End on facts, not summary flourishes.
- Follow this repo's house style in body prose (see
  `.claude/skills/natural-writing` when it applies): plain verbs, no puffery,
  no filler connectives.

## Repo conventions

- `docs/Phase*/` records are Explanation/Reference hybrids by design per existing
  precedent: keep the incident record, design, and acceptance criteria in their
  own sections rather than interleaving them.
- Phase-numbered cross references, env-var tables (`| Env var | Default | Purpose |`),
  and `CLAUDE.md`/`SOURCEPREP.md` conventions take precedence over generic style
  when they conflict.
- New top-level docs belong in `docs/`; user-facing feature docs in `docs/` plus
  the relevant `SOURCEPREP.md`/`AGENTS.md` edit if agent behavior changes.

Source framework: [Diátaxis](https://diataxis.fr/) (Daniele Procida). This skill
is local to this repo; it stands in for the dead `github/agent-skills` source
cited in `2026-10-31-writing-skills-recommendations.md`.