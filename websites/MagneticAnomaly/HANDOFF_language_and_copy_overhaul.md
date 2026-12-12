# HANDOFF — Universal Language, Copywriting & Voice Overhaul (MagneticAnomaly)

> **Read this first.** This is the second handoff document for Magnetic Anomaly. It establishes a comprehensive audit and proposed overhaul of **all text, voice, positioning, and microcopy** across the site, implementing the Universal Content, Writing & Design Craft Framework from `/Volumes/Thunderbolt/AI/ApplicationBrowser/docs/handoffs/2026-10-31-writing-skills-recommendations.md`.
>
> **Repo:** `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly`  
> **Deployment:** Manual build + FTP of `dist/` (NOT Netlify). Do NOT push `main` without Eric's explicit sign-off.

---

## 0. Installed Skills Baseline

The 9 core skills recommended by the framework have been installed directly into `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/.claude/skills` and mirrored into `.agents/skills`:

| Layer | Skill | Local Path | Core Function in this Overhaul |
| :--- | :--- | :--- | :--- |
| **Layer 1: Anti-Slop** | `natural-writing` | `.claude/skills/natural-writing/` | Enforces tone floor; strips AI clichés, buzzwords (*delve, tapestry, pivotal, seamless*), copula substitutions ("serves as"), and puffery. |
| **Layer 2: Interface Craft** | `impeccable` | `.claude/skills/impeccable/` | Microcopy clarity, typography scales, layout rhythm, and UX contrast audits. |
| **Layer 3: Marketing Copy** | `copywriting` | `.claude/skills/copywriting/` | Hero value propositions, customer awareness calibration, swap test, and falsifiability. |
| **Layer 3: Attention Hooks** | `copywriting-hooks` | `.claude/skills/copywriting-hooks/` | Opening hooks across 5 distinct levers (Curiosity, Counter-Intuitive, Problem-Agitate, High-Stakes, Bold Stance). |
| **Layer 3: Conversion CTAs** | `copywriting-cta` | `.claude/skills/copywriting-cta/` | Action-oriented button verbs, psychological triggers, and low-friction next steps. |
| **Layer 3: Content Editing** | `copy-editing` | `.claude/skills/copy-editing/` | **The Seven Sweeps**: Clarity, Voice, Rhythm, Precision, Brevity, Claims, Conversion. |
| **Layer 4: Tech Documentation**| `documentation-writer` | `.claude/skills/documentation-writer/` | Diátaxis classification (Tutorial, How-To, Reference, Explanation) for internal repo docs. |
| **Layer 4: Code Documentation**| `code-documentation` | `.claude/skills/code-documentation/` | In-source docstrings, why-over-what comments, and API schemas. |
| **Layer 5: Developer Articles** | `technical-article-writer`| `.claude/skills/technical-article-writer/` | Long-form case studies and engineering deep-dives. |

---

## 1. Full Inventory of Current Site Language

The Magnetic Anomaly site contains copy across six primary surfaces:

```
[ Stop 01: ORIGIN ]  ──────► Hero Headline & Subtitle Mask Strip
[ Stop 02: PORTFOLIO ] ───► Section Kicker + 5 App Panels (Name, Tag, Tagline, Blurb, Bullets, CTA)
[ Stop 03: MANIFESTO ] ───► Philosophical Drama Headline & Subtitle Mask Strip
[ Stop 04: CONTACT ]  ────► CommLink Inquiries, Email CTA, (Parked FAQ & Contact Form)
[ Stop 05: DIRECTORY ] ───► SystemIndex Live App Directory & Outbound CTAs
[ FOOTER ] ──────────────► Entity Metadata, Coordinates, Legal
[ SCROLLHUD ] ───────────► Right-rail navigation stops & portfolio sub-labels
```

---

## 2. Anti-Slop & Editorial Critique (The Seven Sweeps Audit)

Applying `natural-writing` and `copy-editing` to the incumbent copy reveals several high-priority editorial flaws:

### 2.1 Clichés & Repeated Metaphors
- **"Bridges" Overuse:** 
  - Halbert: *"Halbert **bridges** host management and home automation..."*
  - SourcePrep: *"SourcePrep **bridges the gap** between massive, complex codebases and LLMs..."*
  - *Fix:* Two out of five products rely on the same transition cliché ("bridges / bridges the gap"). Replace with direct functional verbs (*orchestrates, compresses, unifies*).

### 2.2 Unearned Puffery & Superlatives
- **HomeColab:** *"HomeColab is the **ultimate** shared workspace..."*
  - *Fix:* "Ultimate" is textbook unearned marketing puffery (explicitly flagged by `natural-writing`). Name the concrete mechanism instead of claiming supremacy.

### 2.3 Weak or Generic Taglines
- **Applivation:** *"Job applications made easy."*
  - *Critique:* Sounds like a generic 2012 SaaS template. Applivation is a sophisticated native Apple app (Safari extension, iCloud Keychain-style architecture, zero data mining). The tagline completely undersells the technical craft and privacy moat.
- **DebateHaus:** *"Elevating the Digital Public Square."*
  - *Critique:* "Elevating" is corporate buzzword filler. The product is an asynchronous, structured video debate format with pre-debate negotiation. Make it punchy and concrete.

### 2.4 Clunky or Self-Referential Hero Subhead
- **Hero Subtitle:** *"App Design for Humans made by Humans & Computers"*
  - *Critique:* Rhyming "Humans" with "Humans" reads awkwardly; "made by Humans & Computers" sounds like an AI disclaimer rather than a bold studio point of view.

### 2.5 Vague Abstraction in the Manifesto
- **Manifesto Headline:** *"It is what it could be."* / Subtitle: *"So have fun arriving there."*
  - *Critique:* Highly ambiguous. The commented-out predecessor (*"App Design is a Puzzle & Strategy Game"*) carried a much stronger, falsifiable point of view on design craftsmanship.

### 2.6 Monotonous Action CTAs
- Every portfolio panel uses the identical passive label: `"View Website"` (or `"Visit Website"` in Directory).
  - *Critique:* Fails the `copywriting-cta` rule. Different applications have different calls to action (e.g., exploring code context, seeing the host intelligence in action, inspecting the autofill extension).

---

## 3. Proposed Copy Overhaul (Before vs. After Options)

### 3.1 Stop 01: Hero Section

| Element | Incumbent Copy | Proposed Revision A (Bold Stance) | Proposed Revision B (Engineering Craft) |
| :--- | :--- | :--- | :--- |
| **Headline (Drama Serif)** | *We Make Things That Don't Exist Yet.* | **We Build What Software Should Have Been.** | **Instruments for the Edge of Computing.** |
| **Subtitle Mask (Mono)** | App Design for Humans made by Humans & Computers | Systems, interfaces, and local intelligence engineered without compromise. | Native software, autonomous intelligence, and local-first architecture. |
| **HUD Stop Label** | `Origin` | `Origin` | `Origin` |

---

### 3.2 Stop 02: Portfolio Panels (`src/portfolio/panels-data.js`)

#### Panel 1: Halbert
- **Current Tag:** `[ MAC • LINUX • HOME ASSISTANT ]`
- **Current Tagline:** *The mind in your computer and the smart in your home.*
- **Current Blurb:** *Halbert bridges host management and home automation into one local intelligence. It speaks in first person as the machine itself — reading its own sensors, logs, and drives, saying what’s off before it becomes your problem, turning out the lights when you ask, and giving your AI tools MCP access to your systems, their configs, and their hardware.*
- **Revised Tagline:** **A local machine intelligence that manages your systems and your home.**
- **Revised Blurb:** *Halbert unifies host diagnostics and home automation into a single local runtime. It speaks in first person as the machine itself — monitoring sensors, thermals, and storage, resolving issues before they escalate, controlling home hardware, and exposing a native Model Context Protocol (MCP) server so your AI agents can safely inspect and automate your environment.*
- **Revised Bullets:**
  - `Autonomous Hardware & System Triage`
  - `Unified Host Diagnostics + Home Assistant Control`
  - `Native Local MCP Server for AI Agents`
- **Proposed CTA:** `Explore Halbert →`

---

#### Panel 2: Applivation
- **Current Tag:** `[ iCloud / iOS / MacOS ]`
- **Current Tagline:** *Job applications made easy.* *(Weak/generic)*
- **Current Blurb:** *Applivation is an autofill for job applications. It maps your saved career history onto grueling ATS forms in seconds, syncs invisibly through iCloud, and never auto-submits — you review and confirm every field. Privacy-first across iPhone, iPad, and Mac, with no third-party accounts and zero data mining.*
- **Revised Tagline:** **Private, iCloud-native autofill for grueling job applications.**
- **Revised Blurb:** *Applivation turns hours of repetitive job applications into seconds of review. It maps your verified career vault onto complex ATS web forms via a native Safari extension and Apple app ecosystem. Synced privately through your personal iCloud, zero telemetry, zero accounts, and strictly user-confirmed submission.*
- **Revised Bullets:**
  - `One-Click ATS Form Mapping via Safari Extension`
  - `Encrypted iCloud Sync — Zero Accounts or Third-Party Tracking`
  - `Review & Confirm Flow: Never Auto-Submits Without Consent`
- **Proposed CTA:** `View Applivation →`

---

#### Panel 3: SourcePrep
- **Current Tag:** `[ Mac / Win / Linux ]`
- **Current Tagline:** *The Context Engine for AI-Assisted Software Engineering.*
- **Current Blurb:** *SourcePrep bridges the gap between massive, complex codebases and LLMs by providing precise, graph-augmented context. It uses advanced AST parsing to trace dependencies, effectively fighting Context Bloat and reducing token costs.*
- **Revised Tagline:** **High-precision code intelligence and context distillation for LLMs.**
- **Revised Blurb:** *SourcePrep eliminates context bloat when feeding large codebases to AI models. Using tree-sitter AST parsing, local semantic vector indexes, and structural graph traversal, it extracts surgical dependency subgraphs—delivering up to 20:1 token compression with zero hallucinated imports.*
- **Revised Bullets:**
  - `Local Semantic Indexing (Offline ONNX Runtime)`
  - `Deep AST Dependency Graph Tracing`
  - `20:1 Token Compression with Lossless Interface Resolution`
- **Proposed CTA:** `Inspect SourcePrep →`

---

#### Panel 4: HomeColab
- **Current Tag:** `[ iOS ]`
- **Current Tagline:** *Find a Home... Together.*
- **Current Blurb:** *HomeColab is the ultimate shared workspace for homebuyers and a silent intelligence engine for real estate agents. It replaces messy group texts and notification noise with a structured, intent-driven experience.*
- **Revised Tagline:** **The structured collaboration workspace for homebuyers and agents.**
- **Revised Blurb:** *HomeColab replaces fractured group chats, messy link dumps, and email threads with a shared visual workspace. Homebuyers compare listings with unified property cards and ranked alignment scores, while real estate agents gain instant visibility into client priorities without invasive follow-ups.*
- **Revised Bullets:**
  - `Universal Listing Unfurling Across Zillow, Redfin & MLS`
  - `Partner Heat Scores & Multi-Criteria Decision Matrices`
  - `Automated Client Intent Briefings for Agents`
- **Proposed CTA:** `See HomeColab →`

---

#### Panel 5: DebateHaus
- **Current Tag:** `[ Web App ]`
- **Current Tagline:** *Elevating the Digital Public Square.* *(Corporate cliché)*
- **Current Blurb:** *A video-first platform engineered to elevate the quality of online conversation. Moving beyond toxic comment threads, DebateHaus offers a structured, purpose-built format for civil, good-faith debate between creators, intellectuals, and institutions.*
- **Revised Tagline:** **Structured, asynchronous video debate for high-stakes discourse.**
- **Revised Blurb:** *DebateHaus replaces chaotic comment sections and polarized social feeds with a deliberate format for intellectual debate. Participants negotiate topics and terms upfront, record timed video arguments in a distraction-free studio, and publish structured dialogues side-by-side.*
- **Revised Bullets:**
  - `Pre-Debate Topic & Time Limit Negotiation`
  - `Studio-Grade Asynchronous Video Recording`
  - `Side-by-Side Co-Publishing & Moderated Discourse`
- **Proposed CTA:** `Launch DebateHaus →`

---

### 3.3 Stop 03: Manifesto Section

| Element | Incumbent Copy | Option 1 (Craft & Architecture) | Option 2 (Systems & Play) |
| :--- | :--- | :--- | :--- |
| **Headline (Drama Serif)** | *It is what it could be.* | **Software is a physical craft.** | **Complexity is a puzzle. Good software solves it cleanly.** |
| **Masked Subtitle (Mono)** | So have fun arriving there. | Engineered with intention, precision, and respect for the user. | Built for humans who care how tools feel in the hand. |

---

### 3.4 Stop 04: CommLink (Contact)

- **Incumbent:**
  - Kicker: `// CONTACT US`
  - Subhead: `For inquiries, contact:`
  - Button: `Email Us →`
- **Revised Telemetry Style:**
  - Kicker: `// DIRECT TRANSMISSION`
  - Subhead: `Engineering collaborations, architecture inquiries, and advisory:`
  - Button: `Transmit Inquiries →` (or `Contact Engineering →`)

---

### 3.5 Stop 05: SystemIndex & Footer

- **SystemIndex Header / Label:** Add a clear technical kicker above the list: `// OPERATIONAL REGISTRY: 5 ACTIVE SYSTEMS`.
- **Button Microcopy:** Change `"Visit Website"` to `"Open App →"`.
- **Footer Text:** Keep the Brooklyn origin coordinates and entity declaration (`40.6895° N, 73.9646° W`); they reinforce the authentic physical studio identity.

---

## 4. Implementation Rules to Add to Repo (`AGENTS.md` / `CLAUDE.md`)

```markdown
### Content, Voice & Editorial Standards

1. Tone Floor & Anti-Slop:
   - Banned words: delve, underscore, tapestry, landscape (abstract), pivotal, crucial, vibrant, intricate, transformative, synergy, premier, state-of-the-art, seamless, ultimate, elevate.
   - Ban repeated metaphors across portfolio items (e.g. no multiple "bridges").
   - No copula substitutions ("acts as", "serves as" -> use direct verbs "is", "orchestrates", "monitors").

2. Falsifiable Technical Precision:
   - Every claim in product blurbs must be technically accurate to the code (e.g. Tree-sitter AST, ONNX runtime, iCloud Keychain model, MCP server).
   - If a claim or metric cannot be verified, tag it as `[NEED: <evidence>]`.

3. Action-Oriented Microcopy:
   - Avoid generic "View Website" or "Click Here". Use product-specific verbs ("Inspect", "Launch", "Explore").
```

---

## 5. Review & Execution Plan

When you are ready to apply these language updates:
1. **Approve Preferred Options:** Select preferred Hero headline/subtitle and Manifesto direction.
2. **Commit Updates to Single Source of Truth:** Update `src/portfolio/panels-data.js` (taglines, blurbs, compact blurbs, bullets, and CTA labels).
3. **Update Static Markup:** Update Hero, Manifesto, and CommLink strings in `src/App.jsx`.
4. **Run Verification:** `npm run build` to confirm zero JSX syntax errors and verify character-count balance against mobile layout.
