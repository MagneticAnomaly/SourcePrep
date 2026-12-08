# HANDOFF — Site-Wide Copy Options, Writing-Skills Audit & Editorial Recommendations (MagneticAnomaly)

> **Read this first.** This is the companion handoff to [`HANDOFF_portfolio_worktree_layout_postmortem.md`](./HANDOFF_portfolio_worktree_layout_postmortem.md). While the layout handoff covers the structural/CSS architecture in the isolated worktree, **this handoff captures the complete copy and language overhaul** produced with the 9 installed writing and design skills.
>
> **Core Editorial Directive (Eric's Two-Zone Rule):**
> 1. **Zone 1 — Creative & Expressive (Strictly 2 Frames Only):** Only the **large italic serif headline** and **accompanying black mask bar** in **Frame 1 (Hero / Stop 01)** and **Frame 2 (Manifesto / Stop 03)** may be poetic, philosophical, or expressive.
> 2. **Zone 2 — 100% Functional Clarity (Everywhere Else):** All portfolio app descriptions, taglines, compact mobile blurbs, bullet points, section headers, CTAs, contact copy, and directory rows must be **plain-spoken, factual, concrete, and immediately understandable**. Zero marketing puffery, zero melodrama, zero buzzwords.
>
> **Main Repo Workspace:** `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly`  
> **Isolated Worktree Path:** `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/.claude/worktrees/portfolio-layout-redesign/websites/MagneticAnomaly`  
> **Installed Skills Path:** `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/.claude/skills/` (mirrored to `.agents/skills/`)

---

## 0. Installed Writing & Craft Skills Applied

All 9 skills from the Universal Content, Writing & Design Craft Framework are installed in `.claude/skills/` and `.agents/skills/`:

1. **`natural-writing`** — Tone floor & anti-slop linter. Bans AI vocabulary (*delve, underscore, tapestry, landscape, pivotal, transformative, vibrant, seamless, ultimate, elevate, leverage*), copula substitutions (*"serves as"* → *"is"*), and negative parallelism (*"not only X, but also Y"*).
2. **`copy-editing`** — The Seven Sweeps (Clarity, Voice, Rhythm, Precision, Brevity, Claims, Conversion).
3. **`copywriting`** — Value framing, customer awareness calibration, swap test (if a competitor could paste the line on their site unchanged, rewrite it), and falsifiability.
4. **`copywriting-hooks`** — Opening levers applied strictly to the two creative frames (Hero and Manifesto).
5. **`copywriting-cta`** — Clear, low-friction action labels.
6. **`impeccable`** — Typography rhythm, line measure (`50–65ch`), and microcopy clarity.
7. **`documentation-writer`** — Diátaxis pure quadrants for repo documentation.
8. **`code-documentation`** — Why-over-what comments and docstrings.
9. **`technical-article-writer`** — Long-form engineering explanations.

### Incumbent Copy Flaws Identified by the Skills Audit
- **Repeated "Bridges" Cliché:** Both **Halbert** (*"Halbert bridges host management and home automation..."*) and **SourcePrep** (*"SourcePrep bridges the gap between massive, complex codebases and LLMs..."*) rely on the exact same overused metaphor.
- **Unearned Superlatives:** **HomeColab** calls itself *"the ultimate shared workspace"* (flagged by `natural-writing` as unearned puffery) and *"a silent intelligence engine"* (vague abstract jargon for what is actually a shared client preference summary for real estate agents).
- **Undersold / Generic Taglines:** **Applivation** uses *"Job applications made easy."*—which sounds like a generic web form rather than a private Apple-native app + Safari extension backed by iCloud.
- **Corporate Buzzwords:** **DebateHaus** uses *"Elevating the Digital Public Square"* (`elevate` is on the banned buzzword list).
- **Awkward Hero Subhead:** *"App Design for Humans made by Humans & Computers"* repeats *"Humans"* twice in eight words.
- **Cryptic Manifesto:** *"It is what it could be. / So have fun arriving there."* is overly abstract compared to the studio's original, much sharper thesis (*"App design is a puzzle and strategy game."*).

---

## 1. Zone 1: The Two Creative Frames (5 Options Each + Recommendation)

These are the **only two surfaces** on the website where expressive or philosophical copy is permitted.

---

### Frame 1: Hero Section (Stop 01 — `Origin`, `src/App.jsx` lines 361–368)

- **Incumbent:**
  - *Large Italic Serif:* `We Make Things That Don't Exist Yet.`
  - *Black Mask Bar:* `App Design for Humans made by Humans & Computers`

#### 5 Options
1. **Option 1 (Refined Original — Keep the Iconic Headline, Clean Up the Black Bar):**
   - *Large Italic Serif:* **We Make Things That Don't Exist Yet.**
   - *Black Mask Bar:* `Independent software designed and built in Brooklyn.`
2. **Option 2 (Preserve Both Original Lines Verbatim):**
   - *Large Italic Serif:* **We Make Things That Don't Exist Yet.**
   - *Black Mask Bar:* `App Design for Humans made by Humans & Computers`
3. **Option 3 (Human & Machine Craft):**
   - *Large Italic Serif:* **We Make Things That Don't Exist Yet.**
   - *Black Mask Bar:* `Software for humans, built with human craft and machine intelligence.`
4. **Option 4 (The Tools We Wish Existed):**
   - *Large Italic Serif:* **We Build the Software We Wish Existed.**
   - *Black Mask Bar:* `Thoughtful, private tools designed for how people actually work.`
5. **Option 5 (Unexplored Territory):**
   - *Large Italic Serif:* **Software From the Unmapped Edge.**
   - *Black Mask Bar:* `New tools for problems nobody else has solved cleanly.`

> **Recommendation for Frame 1 → Option 1 (or Option 3):**  
> Keep *"We Make Things That Don't Exist Yet."*—it is memorable, distinctive, and sets the right tone at the Enceladus opening shot. For the black bar underneath, Option 1 (*"Independent software designed and built in Brooklyn."*) or Option 3 (*"Software for humans, built with human craft and machine intelligence."*) keeps the spirit of the original without the awkward *"for Humans made by Humans"* repetition.

---

### Frame 2: Manifesto Section (Stop 03 — `Manifesto`, `src/App.jsx` lines 408–420)

- **Incumbent:**
  - *Large Italic Serif:* `It is what it could be.`
  - *Black Mask Bar:* `So have fun arriving there.`
  - *(Commented out in `src/App.jsx`: `App Design is a Puzzle & Strategy Game.` / `We don't make games but we game design`)*

#### 5 Options
1. **Option 1 (The Restored Game-Design Thesis):**
   - *Large Italic Serif:* **App design is a puzzle and strategy game.**
   - *Black Mask Bar:* `We don't make games, but we game design.`
2. **Option 2 (The Incumbent Poetic Line):**
   - *Large Italic Serif:* **It is what it could be.**
   - *Black Mask Bar:* `So have fun arriving there.`
3. **Option 3 (Tactile Physical Craft):**
   - *Large Italic Serif:* **Good software feels like a physical tool.**
   - *Black Mask Bar:* `Every detail is a deliberate choice.`
4. **Option 4 (Clarity out of Complexity):**
   - *Large Italic Serif:* **Hard problems deserve simple tools.**
   - *Black Mask Bar:* `We do the complex engineering so the interface stays quiet.`
5. **Option 5 (Curiosity & Invention):**
   - *Large Italic Serif:* **The best tools change how you think.**
   - *Black Mask Bar:* `Designed with curiosity, rigor, and respect for your time.`

> **Recommendation for Frame 2 → Option 1:**  
> Restore *"App design is a puzzle and strategy game. / We don't make games, but we game design."* (which is currently sitting commented-out in `App.jsx`). It expresses a genuine, memorable point of view about how you approach product design, whereas *"It is what it could be"* feels vague.

---

## 2. Zone 2: Functional Clarity for Every Portfolio Panel & Site Surface (5 Options Each + Recommendation)

Every option below follows the **100% Clarity Rule**: plain English, zero hype, concrete facts about what the software is, what platforms it runs on, and how it works. The 5 options per item vary only in **angle of clarity** (e.g., *Option 1: Balanced Overview*, *Option 2: Workflow & Action Focus*, *Option 3: Technical Architecture Focus*, *Option 4: Problem-Solution Clarity*, *Option 5: Ultra-Concise*).

---

### Item 3: Portfolio Panel 1 — Halbert (`src/portfolio/panels-data.js`)

- **Incumbent:**
  - *Tag:* `[ MAC • LINUX • HOME ASSISTANT ]` / *Mobile:* `[ MAC • LINUX • H.A. ]`
  - *Tagline:* `The mind in your computer and the smart in your home.`
  - *Blurb:* `Halbert bridges host management and home automation into one local intelligence. It speaks in first person as the machine itself — reading its own sensors, logs, and drives, saying what’s off before it becomes your problem, turning out the lights when you ask, and giving your AI tools MCP access to your systems, their configs, and their hardware.`
  - *Bullets:* `Proactive Triage Before It Becomes Your Problem` • `Host Management + Home Automation, Bridged` • `Native MCP Server for AI Tools`

#### Option 1 — Balanced Functional Clarity *(Recommended)*
- **Tag / TagMobile:** `[ MAC • LINUX • HOME ASSISTANT ]` / `[ MAC • LINUX • H.A. ]`
- **Tagline:** `Local computer monitoring and smart home control in one app.`
- **Blurb:** `Halbert runs locally on your Mac or Linux machine to monitor system health and control your smart home. It tracks CPU temperatures, disk health, and system logs—alerting you in first person before small issues become crashes. It connects directly to Home Assistant to control lights and devices, and includes a built-in Model Context Protocol (MCP) server so AI tools can safely inspect your system.`
- **BlurbCompact:** `Monitors computer health and controls Home Assistant devices locally from your Mac or Linux desktop. Alerts you before hardware issues escalate and includes a built-in MCP server for AI tools.`
- **Bullets:**
  - `Real-time disk, thermal, and system health alerts`
  - `Direct Home Assistant device and scene control`
  - `Built-in Model Context Protocol (MCP) server for AI tools`

#### Option 2 — Preserved Voice, De-Clichéd (Keeps "The mind in your computer..." hook, fixes the "bridges" body)
- **Tag / TagMobile:** `[ MAC • LINUX • HOME ASSISTANT ]` / `[ MAC • LINUX • H.A. ]`
- **Tagline:** `The mind in your computer and the smart in your home.`
- **Blurb:** `Halbert combines local computer diagnostics and Home Assistant automation in one app. It speaks in first person as the machine itself—reading sensors, logs, and drives, flagging what is wrong before it becomes a crash, controlling your home devices on command, and giving your AI tools local MCP access to your system and hardware.`
- **BlurbCompact:** `Combines host diagnostics and home automation into one local app. Speaks as the machine itself—flagging hardware issues early, controlling Home Assistant devices, and giving AI tools MCP access.`
- **Bullets:**
  - `Proactive hardware and log diagnostics before failures occur`
  - `Unified computer monitoring and Home Assistant control`
  - `Local MCP server for AI coding and system tools`

#### Option 3 — Technical & Architecture Focus
- **Tag / TagMobile:** `[ MAC • LINUX • HOME ASSISTANT ]` / `[ MAC • LINUX • H.A. ]`
- **Tagline:** `Local system diagnostics, Home Assistant integration, and MCP server.`
- **Blurb:** `Halbert is a local daemon and desktop utility for macOS and Linux. It continuously reads hardware sensors, SMART drive metrics, and OS logs to detect system degradation early. It integrates bidirectionally with Home Assistant for local room automation and exposes a Model Context Protocol (MCP) server so AI agents can query host state and configurations.`
- **BlurbCompact:** `A local macOS and Linux utility that monitors hardware sensors and logs, controls Home Assistant devices, and exposes a local MCP server for AI agents.`
- **Bullets:**
  - `Continuous hardware sensor, drive, and OS log monitoring`
  - `Bidirectional Home Assistant integration`
  - `Local MCP server exposing host configuration and state`

#### Option 4 — Problem → Solution Clarity
- **Tag / TagMobile:** `[ MAC • LINUX • HOME ASSISTANT ]` / `[ MAC • LINUX • H.A. ]`
- **Tagline:** `Know what your computer and smart home are doing without digging through logs.`
- **Blurb:** `Instead of hiding hardware warnings in system logs, Halbert monitors your Mac or Linux computer continuously and tells you in plain English when drives, fans, or services need attention. It also connects to Home Assistant so you can control lights and smart devices from the same local interface, while giving your AI tools direct MCP access to your machine.`
- **BlurbCompact:** `Monitors your Mac or Linux machine and alerts you in plain English when hardware or services need attention. Connects to Home Assistant and includes a local MCP server.`
- **Bullets:**
  - `Plain-English alerts for drive, thermal, and service issues`
  - `Voice and text control for Home Assistant devices`
  - `Native MCP server for AI assistants`

#### Option 5 — Ultra-Concise (Short Scan)
- **Tag / TagMobile:** `[ MAC • LINUX • HOME ASSISTANT ]` / `[ MAC • LINUX • H.A. ]`
- **Tagline:** `Local host diagnostics and Home Assistant control.`
- **Blurb:** `Halbert monitors your Mac or Linux hardware—tracking sensors, logs, and drives to catch issues before they cause downtime. It links directly to Home Assistant for smart home control and provides a local MCP server for AI tools.`
- **BlurbCompact:** `Monitors Mac and Linux hardware health, controls Home Assistant devices, and provides a local MCP server for AI tools.`
- **Bullets:**
  - `Hardware sensor, log, and drive monitoring`
  - `Home Assistant smart home integration`
  - `Local MCP server for AI tools`

> **Recommendation for Halbert → Option 1 (or Option 2 if you want to keep the *"The mind in your computer..."* tagline):**  
> Option 1 tells a first-time visitor what Halbert actually does in the first seven words (*"Local computer monitoring and smart home control"*), while Option 2 keeps your original tagline and cleans up the body copy.

---

### Item 4: Portfolio Panel 2 — Applivation (`src/portfolio/panels-data.js`)

- **Incumbent:**
  - *Tag:* `[ iCloud / iOS / MacOS ]`
  - *Tagline:* `Job applications made easy.`
  - *Blurb:* `Applivation is an autofill for job applications. It maps your saved career history onto grueling ATS forms in seconds, syncs invisibly through iCloud, and never auto-submits — you review and confirm every field. Privacy-first across iPhone, iPad, and Mac, with no third-party accounts and zero data mining.`
  - *Bullets:* `Autofill ATS Forms in Seconds` • `iCloud Sync, Zero Data Mining` • `Review & Confirm — Never Auto-Submits`

#### Option 1 — Balanced Functional Clarity *(Recommended)*
- **Tag / TagMobile:** `[ iCloud • iOS • macOS ]` / `[ iOS • macOS ]`
- **Tagline:** `Private job application autofill for Mac, iPhone, and iPad.`
- **Blurb:** `Applivation fills out repetitive job application forms automatically using a native Safari extension. It maps your saved work history, education, and links onto complex ATS portals (like Workday, Greenhouse, and Lever) in seconds. Your data stays private in your personal iCloud account with zero third-party servers or tracking, and you review every field before submitting.`
- **BlurbCompact:** `Fills out job application forms in Safari on Mac, iPhone, and iPad. Your work history syncs privately through iCloud like Apple Passwords, and you review every field before submitting.`
- **Bullets:**
  - `Safari extension fills ATS job application forms in seconds`
  - `Private iCloud sync with no third-party accounts or data mining`
  - `Review-and-confirm workflow—never auto-submits`

#### Option 2 — Apple Passwords Analogy (Uses the strong comparison currently hidden in mobile `blurbCompact`)
- **Tag / TagMobile:** `[ iCloud • iOS • macOS ]` / `[ iOS • macOS ]`
- **Tagline:** `Autofill for job applications, built on iCloud like Apple Passwords.`
- **Blurb:** `Applivation works like Apple Passwords for your career history. Store your work experience, education, and standard answers once, and the Safari extension maps them onto multi-page ATS job forms in seconds. Everything syncs across your Mac, iPhone, and iPad through your own iCloud container—never touching external servers and never submitting until you confirm.`
- **BlurbCompact:** `Works like Apple Passwords for job applications. Maps your saved career history onto ATS forms in Safari, syncs privately across Apple devices via iCloud, and never auto-submits.`
- **Bullets:**
  - `One-tap Safari autofill for Workday, Greenhouse, and Lever`
  - `Synced via personal iCloud—never leaves your Apple devices`
  - `You review and confirm every field before submission`

#### Option 3 — Technical & Privacy Focus
- **Tag / TagMobile:** `[ iCloud • iOS • macOS ]` / `[ iOS • macOS ]`
- **Tagline:** `Native Apple career vault and Safari extension for ATS forms.`
- **Blurb:** `Applivation pairs a native macOS and iOS career database with a Safari Web Extension that detects and populates applicant tracking system (ATS) fields. Unlike browser extensions that harvest resume data onto third-party servers, Applivation stores your profile strictly inside your private iCloud database with mandatory human review on every form.`
- **BlurbCompact:** `Native macOS and iOS career vault with a Safari extension for ATS job forms. Stores data exclusively in your private iCloud container with mandatory review before submitting.`
- **Bullets:**
  - `Automatic field detection across major ATS platforms`
  - `Zero external servers, accounts, or resume tracking`
  - `Mandatory human review prior to form submission`

#### Option 4 — Problem → Solution Clarity
- **Tag / TagMobile:** `[ iCloud • iOS • macOS ]` / `[ iOS • macOS ]`
- **Tagline:** `Stop re-typing your resume into every job application portal.`
- **Blurb:** `Applying for jobs usually means copying and pasting the same resume details into dozens of incompatible web forms. Applivation saves your career history on your Mac, iPhone, and iPad and fills those forms automatically in Safari. Your information syncs privately through iCloud, and you verify every answer before sending.`
- **BlurbCompact:** `Saves your career history on Mac, iPhone, and iPad so you never have to re-type your resume into job portals. Fills forms in Safari, syncs via iCloud, and lets you confirm every field.`
- **Bullets:**
  - `Eliminates manual copy-pasting on job portals`
  - `Private iCloud sync across Mac, iPhone, and iPad`
  - `Review and edit every field before submitting`

#### Option 5 — Ultra-Concise (Short Scan)
- **Tag / TagMobile:** `[ iCloud • iOS • macOS ]` / `[ iOS • macOS ]`
- **Tagline:** `Safari autofill for job applications, synced via iCloud.`
- **Blurb:** `Applivation maps your saved work history onto ATS job forms in seconds across Mac, iPhone, and iPad. Data stays in your personal iCloud account with zero tracking, and you confirm every field before submitting.`
- **BlurbCompact:** `Maps your saved work history onto ATS job forms in Safari across Mac, iPhone, and iPad. Synced privately via iCloud.`
- **Bullets:**
  - `Autofills ATS forms in seconds`
  - `iCloud sync with zero data mining`
  - `Review and confirm—never auto-submits`

> **Recommendation for Applivation → Option 1 or Option 2:**  
> Look at your current `blurbCompact` in `panels-data.js`: it already had the great line *"powered by iCloud much like your Passwords app"*, which wasn't in the desktop blurb! **Option 2** brings that crystal-clear Apple Passwords analogy to desktop and mobile alike, while **Option 1** states the platform and privacy model right in the tagline.

---

### Item 5: Portfolio Panel 3 — SourcePrep (`src/portfolio/panels-data.js`)

- **Incumbent:**
  - *Tag:* `[ Mac / Win / Linux ]`
  - *Tagline:* `The Context Engine for AI-Assisted Software Engineering.`
  - *Blurb:* `SourcePrep bridges the gap between massive, complex codebases and LLMs by providing precise, graph-augmented context. It uses advanced AST parsing to trace dependencies, effectively fighting Context Bloat and reducing token costs.`
  - *Bullets:* `Native Semantic Search (Local ONNX)` • `Code Graph & Trace Expansion` • `Smart Token Compression (20:1 ratio)`

#### Option 1 — Balanced Functional Clarity *(Recommended)*
- **Tag / TagMobile:** `[ Mac • Win • Linux ]` / `[ Mac • Win • Linux ]`
- **Tagline:** `Local codebase indexing and precise context for AI coding tools.`
- **Blurb:** `SourcePrep indexes your codebase locally so AI coding agents start with an accurate map of your project instead of guessing with keyword search. It combines AST dependency parsing with offline semantic search to deliver only the exact files, symbols, and call chains a task requires—cutting prompt token usage by up to 20:1 over MCP.`
- **BlurbCompact:** `Indexes your codebase locally with AST dependency graphs and offline semantic search, serving exact context to AI coding agents over MCP at up to 20:1 token compression.`
- **Bullets:**
  - `Local semantic search (offline ONNX embeddings)`
  - `Structural AST code graph & blast-radius tracing`
  - `Up to 20:1 token compression over MCP`

#### Option 2 — Preserved Tagline, Cleaned Body (Removes "bridges the gap" and capital "Context Bloat")
- **Tag / TagMobile:** `[ Mac • Win • Linux ]` / `[ Mac • Win • Linux ]`
- **Tagline:** `The context engine for AI-assisted software engineering.`
- **Blurb:** `SourcePrep gives LLMs and coding agents precise, graph-backed context from large codebases. It runs locally on your machine, using AST parsing and offline vector embeddings to trace imports, call chains, and dependencies—eliminating context bloat and cutting token usage by up to 20:1.`
- **BlurbCompact:** `Gives AI coding agents precise, graph-backed context from large repositories using local AST parsing and offline embeddings, reducing token usage by up to 20:1.`
- **Bullets:**
  - `Local semantic search (offline ONNX)`
  - `AST code graph & dependency trace expansion`
  - `20:1 prompt token compression`

#### Option 3 — Technical & MCP Workflow Focus
- **Tag / TagMobile:** `[ Mac • Win • Linux • MCP ]` / `[ Mac • Win • Linux ]`
- **Tagline:** `Structural code graph and local MCP context server for coding agents.`
- **Blurb:** `SourcePrep builds a persistent local index of your repository—combining Tree-sitter AST call graphs, offline ONNX embeddings, and architectural audit checks. Connected to Claude Code, Cursor, or any MCP client, it answers orientation, semantic search, and impact-radius queries in milliseconds without uploading your source code to a third-party indexer.`
- **BlurbCompact:** `Builds a persistent local AST and semantic index of your repository, serving search, orientation, and blast-radius context to AI coding agents over MCP.`
- **Bullets:**
  - `Tree-sitter AST graph + offline ONNX vector search`
  - `Serves Claude Code, Cursor, and IDEs via one local MCP server`
  - `20:1 token reduction vs. raw file dumping`

#### Option 4 — Problem → Solution Clarity
- **Tag / TagMobile:** `[ Mac • Win • Linux ]` / `[ Mac • Win • Linux ]`
- **Tagline:** `Give AI coding agents the exact code context they need—not the whole repo.`
- **Blurb:** `On large repositories, AI agents burn time and tokens grepping through hundreds of files or missing hidden callers. SourcePrep pre-indexes your project's dependency graph and semantic structure on your machine, handing your agent the exact symbols and call chains needed before it edits a single line.`
- **BlurbCompact:** `Pre-indexes your codebase's dependency graph locally so AI agents get the exact symbols and call chains they need without burning tokens on grep.`
- **Bullets:**
  - `Offline semantic code search via local ONNX`
  - `Call-chain and dependency blast-radius analysis`
  - `Cuts prompt tokens by up to 20:1`

#### Option 5 — Ultra-Concise (Short Scan)
- **Tag / TagMobile:** `[ Mac • Win • Linux ]` / `[ Mac • Win • Linux ]`
- **Tagline:** `Local code graph and semantic search for AI agents.`
- **Blurb:** `SourcePrep indexes your repository locally using AST parsing and offline ONNX embeddings. It serves source-cited dependency context to AI coding tools over MCP, reducing token usage by up to 20:1.`
- **BlurbCompact:** `Indexes your repository locally with AST graphs and ONNX embeddings, serving compact context to AI agents over MCP.`
- **Bullets:**
  - `Local ONNX semantic search`
  - `AST dependency and impact graph`
  - `20:1 token compression over MCP`

> **Recommendation for SourcePrep → Option 1 (or Option 3):**  
> Matches SourcePrep's actual product positioning (*"local codebase indexing so AI coding agents start from a structural map instead of grep"*), eliminates the repeated *"bridges the gap"* cliché, and mentions MCP directly.

---

### Item 6: Portfolio Panel 4 — HomeColab (`src/portfolio/panels-data.js`)

- **Incumbent:**
  - *Tag:* `[ iOS ]`
  - *Tagline:* `Find a Home... Together.`
  - *Blurb:* `HomeColab is the ultimate shared workspace for homebuyers and a silent intelligence engine for real estate agents. It replaces messy group texts and notification noise with a structured, intent-driven experience.`
  - *Bullets:* `Universal Link Unfurling` • `Partner Alignment & Heat Scores` • `Smart Agent Briefings`

#### Option 1 — Balanced Functional Clarity *(Recommended)*
- **Tag / TagMobile:** `[ iOS ]` / `[ iOS ]`
- **Tagline:** `Shared home search workspace for couples and their real estate agent.`
- **Blurb:** `HomeColab replaces scattered group texts with one organized place to search for a home together. Paste listing links from Zillow, Redfin, or MLS to create clean property cards, compare ratings side-by-side with your partner, and automatically share your top priorities with your real estate agent.`
- **BlurbCompact:** `Replaces scattered group texts with a shared home search workspace. Save listings from any real estate site, compare ratings with your partner, and keep your agent updated.`
- **Bullets:**
  - `Automatic listing cards from Zillow, Redfin, and MLS links`
  - `Side-by-side partner ratings and alignment scores`
  - `Clear preference summaries for your real estate agent`

#### Option 2 — Preserved Tagline, De-Puffed Body (Keeps "Find a Home... Together.", removes "ultimate" & "silent intelligence engine")
- **Tag / TagMobile:** `[ iOS ]` / `[ iOS ]`
- **Tagline:** `Find a Home... Together.`
- **Blurb:** `HomeColab is a shared workspace for people buying a home together and the real estate agent working with them. It replaces messy group texts with organized listing cards from any real estate site, side-by-side partner rankings, and clear preference summaries so your agent always knows which homes actually matter.`
- **BlurbCompact:** `A shared workspace for homebuyers and their real estate agent—replacing messy group texts with organized listing cards, partner rankings, and clear agent summaries.`
- **Bullets:**
  - `Universal listing unfurling from Zillow, Redfin, and MLS`
  - `Partner alignment & mutual favorite rankings`
  - `Automatic client preference briefings for agents`

#### Option 3 — Feature & Workflow Focus
- **Tag / TagMobile:** `[ iOS ]` / `[ iOS ]`
- **Tagline:** `Save listings from any app, rank favorites together, and stay aligned.`
- **Blurb:** `When two people search for a home across different listing apps, links get buried in text threads. HomeColab lets you share listings from Zillow, Redfin, or StreetEasy into a single iOS workspace where both partners can rate pros and cons, stack-rank favorites, and coordinate tours with their agent.`
- **BlurbCompact:** `Share listings from any real estate app into one iOS workspace where co-buyers can rate pros and cons, rank favorites, and coordinate with their agent.`
- **Bullets:**
  - `Imports listings from Zillow, Redfin, StreetEasy, and MLS`
  - `Shared pros/cons notes and partner heat scores`
  - `Real-time preference sync with your agent`

#### Option 4 — Problem → Solution Clarity
- **Tag / TagMobile:** `[ iOS ]` / `[ iOS ]`
- **Tagline:** `Replace chaotic real estate text threads with one shared list.`
- **Blurb:** `Buying a home with a partner usually turns into hundreds of text messages full of unorganized links. HomeColab turns every listing URL into a structured property card, shows where you and your partner agree or disagree, and gives your real estate agent a clear view of what you want next.`
- **BlurbCompact:** `Turns messy real estate text threads into an organized shared list. Unfurls listing URLs, shows where you and your partner agree, and keeps your agent informed.`
- **Bullets:**
  - `Turns any listing link into a clean property card`
  - `Highlights where co-buyers agree and disagree`
  - `Gives agents clear visibility into client priorities`

#### Option 5 — Ultra-Concise (Short Scan)
- **Tag / TagMobile:** `[ iOS ]` / `[ iOS ]`
- **Tagline:** `Collaborative home search for co-buyers and agents.`
- **Blurb:** `HomeColab organizes your home search in one shared iOS app. Import listings from any real estate site, compare ratings with your partner, and share your ranked favorites directly with your agent.`
- **BlurbCompact:** `Organizes your home search in one shared iOS app—import listings from any site, compare partner ratings, and share favorites with your agent.`
- **Bullets:**
  - `Universal listing link unfurling`
  - `Partner alignment and favorite rankings`
  - `Shared priority summaries for agents`

> **Recommendation for HomeColab → Option 1 or Option 2:**  
> Option 2 keeps *"Find a Home... Together."* if you like the warmth of that line while stripping out *"the ultimate shared workspace"* and *"silent intelligence engine"* in favor of plain facts. Option 1 makes the tagline itself 100% self-explanatory.

---

### Item 7: Portfolio Panel 5 — DebateHaus (`src/portfolio/panels-data.js`)

- **Incumbent:**
  - *Tag:* `[ Web App ]`
  - *Tagline:* `Elevating the Digital Public Square.`
  - *Blurb:* `A video-first platform engineered to elevate the quality of online conversation. Moving beyond toxic comment threads, DebateHaus offers a structured, purpose-built format for civil, good-faith debate between creators, intellectuals, and institutions.`
  - *Bullets:* `Structured Pre-Debate Negotiation` • `Private Video Recording Environment` • `Co-Creator Publishing & Engagement`

#### Option 1 — Balanced Functional Clarity *(Recommended)*
- **Tag / TagMobile:** `[ Web App ]` / `[ Web App ]`
- **Tagline:** `Structured video debates with agreed-upon rules and time limits.`
- **Blurb:** `DebateHaus is a web platform for civil, long-form video debate. Before recording, both participants agree on the topic, format, and speaking time limits. They record their exchanges in a dedicated browser studio without live shouting over each other, and publish the finished debate side-by-side for audiences to watch.`
- **BlurbCompact:** `A web platform for structured video debates. Participants agree on topics and time limits upfront, record in a dedicated browser studio, and publish side-by-side.`
- **Bullets:**
  - `Upfront agreement on topics, format, and speaking limits`
  - `Private in-browser video recording studio`
  - `Side-by-side dual publishing for both participants`

#### Option 2 — Creator & Public Discourse Focus
- **Tag / TagMobile:** `[ Web App ]` / `[ Web App ]`
- **Tagline:** `A purpose-built format for civil, good-faith video debate.`
- **Blurb:** `Instead of chaotic comment threads or interruption-heavy livestreams, DebateHaus gives creators, writers, and researchers a structured format to debate ideas on video. Participants negotiate the terms before going on camera, record timed arguments in a private studio, and co-publish the conversation to both of their audiences.`
- **BlurbCompact:** `Gives creators and writers a structured format for video debate—negotiate terms upfront, record timed arguments in a private studio, and co-publish to both audiences.`
- **Bullets:**
  - `Structured pre-debate topic and rule negotiation`
  - `Focused, distraction-free video recording studio`
  - `Shared co-creator publishing and audience engagement`

#### Option 3 — Workflow Step-by-Step Clarity
- **Tag / TagMobile:** `[ Web App ]` / `[ Web App ]`
- **Tagline:** `Invite, agree on terms, record, and co-publish structured video debates.`
- **Blurb:** `DebateHaus turns online disagreement into a clear four-step workflow: send an invitation, agree on the exact question and round structure, record timed video exchanges in a private studio, and publish the completed debate. Both speakers get equal time and a permanent side-by-side record of the conversation.`
- **BlurbCompact:** `A four-step video debate platform: invite a counterpart, agree on the question and round timers, record in a private studio, and publish side-by-side.`
- **Bullets:**
  - `Built-in invitation and terms negotiation workflow`
  - `Timed round-by-round video recording studio`
  - `Equal-time side-by-side playback and co-publishing`

#### Option 4 — Problem → Solution Clarity
- **Tag / TagMobile:** `[ Web App ]` / `[ Web App ]`
- **Tagline:** `Online debate built around clear rules instead of comment-section noise.`
- **Blurb:** `Most online debates fail because there are no agreed-upon boundaries or time limits. DebateHaus solves this by letting two speakers lock in the topic and rules before recording begins, capture their arguments in a private video studio, and publish a clean, uninterrupted exchange.`
- **BlurbCompact:** `Replaces unstructured comment fights with rule-based video debates where both speakers agree on the topic and time limits before recording.`
- **Bullets:**
  - `Pre-debate rule and topic agreement`
  - `Private browser video recording environment`
  - `Co-creator publishing and structured viewer feedback`

#### Option 5 — Ultra-Concise (Short Scan)
- **Tag / TagMobile:** `[ Web App ]` / `[ Web App ]`
- **Tagline:** `Structured video debate platform for creators and thinkers.`
- **Blurb:** `DebateHaus lets two speakers negotiate debate terms upfront, record timed arguments in a private video studio, and publish side-by-side exchanges designed for civil discussion.`
- **BlurbCompact:** `Lets two speakers negotiate debate terms upfront, record timed arguments on video, and publish side-by-side discussions.`
- **Bullets:**
  - `Structured pre-debate negotiation`
  - `Private video recording studio`
  - `Co-creator side-by-side publishing`

> **Recommendation for DebateHaus → Option 1 (or Option 3):**  
> Notice how DebateHaus's mockup cells are literally labeled `INVITE` → `TERMS` → `RECORDING` → `PUBLISHED`. **Option 1** and **Option 3** explain that exact 4-step workflow in plain English, eliminating *"Elevating the Digital Public Square"* and *"engineered to elevate"*.

---

### Item 8: Parked Portfolio Panel — DinnerVision (`src/portfolio/panels-data.js`, currently commented out)

- **Incumbent:**
  - *Tag:* `[ iOS / MOBILE ]`
  - *Tagline:* `Turn what you have into what you can cook.`
  - *Blurb:* `An intelligent mobile app designed to eliminate decision fatigue. Harnessing the power of computer vision, it instantly transforms the random ingredients in your fridge into delicious, actionable meal ideas.`
  - *Bullets:* `Camera-First Ingredient Detection` • `Smart Pantry Assumptions` • `Custom Recipe Generation`

#### 5 Grounded Clarity Options (Ready for when DinnerVision is un-parked)
1. **Option 1 (Keep Strong Tagline, De-Fluff Body — Recommended):**
   - *Tagline:* `Turn what you have into what you can cook.`
   - *Blurb:* `DinnerVision uses your iPhone camera to scan the ingredients in your fridge and pantry, automatically assumes basic staples like oil and salt, and generates step-by-step recipes you can cook right away.`
   - *BlurbCompact:* `Snap a photo of your fridge or pantry and get step-by-step recipes you can make right now with the ingredients on hand.`
   - *Bullets:* `Camera-first ingredient detection` • `Automatic pantry staple assumptions` • `Step-by-step recipe generation`
2. **Option 2 (Direct Functional):**
   - *Tagline:* `Scan your fridge with your camera to get recipes you can make tonight.`
   - *Blurb:* `Point your phone camera at your open fridge or pantry shelves. DinnerVision identifies the ingredients you already have, pairs them with standard kitchen staples, and suggests practical meals with clear cooking instructions.`
3. **Option 3 (Problem → Solution):**
   - *Tagline:* `Practical dinner recipes generated from a photo of your fridge.`
   - *Blurb:* `Instead of searching for recipes and buying missing groceries, DinnerVision starts with the food you already own. Scan your shelves, pick a meal match, and follow guided cook-mode steps.`
4. **Option 4 (Workflow Focus — Matches `SCAN → AI MATCH → RECIPE → COOK MODE` mockup cells):**
   - *Tagline:* `From a photo of your fridge to a step-by-step recipe in seconds.`
   - *Blurb:* `Scan your refrigerator shelves, review the detected ingredients, choose from tailored meal matches, and follow a clean step-by-step cook mode—using what is already in your kitchen.`
5. **Option 5 (Ultra-Concise):**
   - *Tagline:* `Camera ingredient scanner and recipe generator for iOS.`
   - *Blurb:* `Identifies ingredients in your fridge from a photo and generates practical recipes using what you already have on hand.`

---

### Item 9: Supporting Surfaces (Portfolio Header, Contact, Directory, CTA Buttons, Footer)

All remaining UI surfaces are purely functional and navigational. Here are 5 clean options for the section labels and CTAs:

| Surface | Option 1 (Current / Classic — *Recommended*) | Option 2 (Direct Studio) | Option 3 (Product-Named CTAs) | Option 4 (Minimalist) | Option 5 (Technical Index) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Portfolio Header** | `// OUR WORK` + `Portfolio` | `// PRODUCTS` + `Portfolio` | `// OUR WORK` + `Projects` | `Portfolio` (no kicker) | `// 02` + `Portfolio` |
| **Panel CTA Button** | `View Website` | `Visit Website` | `Visit {panel.name}` | `Open Site` | `Launch Site` |
| **Contact Section** | `// CONTACT US`<br>`For inquiries, contact:`<br>`Email Us →` | `// CONTACT`<br>`Questions or inquiries:`<br>`Send an Email →` | `// CONTACT US`<br>`Get in touch with Magnetic Anomaly:`<br>`Email Us →` | `Contact`<br>`Get in touch:`<br>`Email Us →` | `// INQUIRIES`<br>`Direct studio contact:`<br>`Email Us →` |
| **Directory Rows** | `Visit Website →` | `Open Site →` | `Visit {app.name} →` | `Website →` | `Launch →` |
| **Footer** | Keep current verbatim (`ENTITY: MAGNETIC ANOMALY LLC.` / `ORIGIN: CLINTON HILL, BROOKLYN` / `COORDS: 40.6895° N, 73.9646° W`) | Same | Same | Same | Same |

> **Recommendation for Supporting Surfaces → Option 1 (with optional Option 3 `Visit {panel.name}` or unified `Visit Website`):**  
> Currently, `Panel.jsx` says `View Website` while `SystemIndex` at the bottom says `Visit Website`. Unifying both to `Visit Website` (or keeping them as-is) is clean, predictable, and zero-friction.

---

## 3. Master Recommended Drop-In Summary

When we are ready to execute the copy pass in the worktree, here is the complete recommended set at a glance:

1. **Hero (`src/App.jsx`):**
   - Headline: *We Make Things That Don't Exist Yet.*
   - Black Bar: `Independent software designed and built in Brooklyn.` *(or keep `App Design for Humans made by Humans & Computers`)*
2. **Manifesto (`src/App.jsx`):**
   - Headline: *App design is a puzzle and strategy game.*
   - Black Bar: `We don't make games, but we game design.`
3. **Portfolio Panels (`src/portfolio/panels-data.js`):**
   - **Halbert:** Option 1 (or Option 2) — removes *"bridges"*, states clearly that it monitors Mac/Linux hardware, controls Home Assistant, and runs a local MCP server.
   - **Applivation:** Option 1 (or Option 2) — replaces generic *"Job applications made easy"* with clear Apple-native / Safari extension / iCloud Passwords-style autofill description.
   - **SourcePrep:** Option 1 — removes *"bridges the gap"*, explains local AST + offline ONNX indexing and 20:1 MCP token compression.
   - **HomeColab:** Option 1 (or Option 2) — removes *"ultimate"* and *"silent intelligence engine"*, explains listing unfurling, partner ratings, and agent summaries.
   - **DebateHaus:** Option 1 — removes *"Elevating the Digital Public Square"*, explains upfront rule/timer agreement, browser recording studio, and side-by-side co-publishing.
