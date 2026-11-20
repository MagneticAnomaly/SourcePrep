// Single source of truth for the Payloads portfolio carousel AND the footer
// SystemIndex. Adding/removing a project is one entry here; the GSAP timeline
// (App.jsx) and the footer both derive from `panels`.
//
// Schema:
//   {
//     id, status: 'live' | 'placeholder',   // SystemIndex filters to status==='live'
//     name, tag, icon, url,                  // url:null for placeholder (excluded from footer)
//     tagMobile?,                            // bracket tag shown below md only (falls back to tag)
//     tagline (short — footer + panel <strong> lead),
//     blurb (panel body only; two or three plain sentences, under about
//            240 characters, so the same words fit a phone and a desktop),
//     blurbCompact? (optional shorter body for phones and short windows; no
//                   live panel sets one — reach for it only if a blurb has
//                   to run long),
//     bullets: [..],
//     cardOverlay?: boolean,                 // optional hover-gradient overlay (SourcePrep only)
//     mockup: { type, ...variantProps }
//   }
//
// Mockup variants (the only per-panel variation):
//   - desktop-browser:        one browser frame, inner anim xPercent
//   - dual-phone-image:        two phone frames w/ remote screenshots, inner anim yPercent
//   - dual-phone-placeholder:  two phone frames w/ bespoke gradient/label cells, inner anim yPercent
//   - hybrid-desktop-phones:   2 phones -> 1 desktop, 2-state yPercent reveal
//   - hybrid-tablet-desktop:   1 tablet (lifted Halbert kiosk plate, animated
//                              in place — a single screen, no inner scroll)
//                              -> 1 desktop, 2-state yPercent reveal
//
// GUARDRAIL: `panels` is a module-level const. If it ever becomes dynamic
// (state/fetch), ScrollTrigger.refresh() must run after the post-update commit —
// pin start/end are measured from the DOM at creation time.

export const panels = [
  {
    id: 'halbert',
    status: 'live',
    name: 'Halbert',
    tag: '[ Mac • Linux • Home Assistant ]',
    tagMobile: '[ Mac • Linux • H.A. ]',
    icon: '/Halbert-logo.svg',
    url: 'https://halbert.computer',
    tagline: 'The mind in your computer and the smart in your home.',
    blurb: 'Halbert runs locally and speaks in the first person, as the machine itself. It reads its own sensors, logs and drives and says what\'s off before it becomes your problem. Ask, and it turns out the lights.',
    bullets: [
      'Controls Home Assistant by voice or text',
      'Built-in MCP server for AI tools',
      'Can run fully offline on local models',
    ],
    // Mockup: hybrid — the kiosk tablet lifted from halbert.computer's intro
    // stop (complete with the Voice Mode mark's looping SVG animation) as
    // state 1, the desktop template as state 2. The tablet is a single
    // screen (one device, like a phone — not a 2-screen set) and animates
    // in place, so it carries no inner scroll of its own.
    mockup: {
      type: 'hybrid-tablet-desktop',
      desktop: {
        title: 'halbert-dashboard',
        // Screenshot of the Tauri/web app lands here later — a data-only
        // swap, same graceful pattern as every other panel.
        // src: '/images/Halbert-desktop-dashboard.png',
        // alt: 'Halbert host dashboard',
        emoji: '🖥️',
        label: 'HOST DASHBOARD',
        labelClass: 'font-mono text-[10px] text-telemetry',
      },
    },
  },

  {
    id: 'applivation',
    status: 'live',
    name: 'Applivation',
    tag: '[ iPhone • iPad • Mac ]',
    icon: '/Applivation-logo.png',
    url: 'https://applivation.app',
    tagline: 'Private autofill for job applications.',
    blurb: 'Save your career history once, and Applivation\'s Safari extension fills job application forms from it in seconds. You review and confirm every field, and it never submits for you. Your details sync through iCloud, like your Passwords app.',
    bullets: [
      'No third-party account, no data mining',
      'Form fields detected on-device',
      'One purchase for iPhone, iPad and Mac',
    ],
    // Mockup: hybrid — COMPOSES the two existing templates as the two states
    // of one yPercent reveal. State 1 = a set of 2 phones (the dual-phone
    // template, static — exactly like the first state of HomeColab /
    // DinnerVision / DebateHaus). State 2 = 1 desktop (the desktop-browser
    // template, static — exactly like SourcePrep's frame). Applivation is BOTH
    // a Mac app + Safari extension AND an iOS/iPadOS app, so neither pure
    // variant tells the whole story; this sequences phone -> desktop.
    //
    // 3 screenshots total: phones[0], phones[1] (state 1) + desktop (state 2).
    // Each screen is graceful — an <img> when {src, alt} is present, else a
    // branded placeholder ({label, emoji, labelClass}). Ships now with
    // placeholders; adding src to a screen swaps it to the real screenshot
    // (data-only change here). The timeline loop picks yPercent for any type
    // that isn't 'desktop-browser' — no App.jsx edit needed.
    mockup: {
      type: 'hybrid-desktop-phones',
      desktop: {
        title: 'applivation-vault',
        src: '/images/Applivation-desktop-vault.png',
        alt: 'Applivation Mac vault with stored career information',
        hideChrome: true,
      },
      phones: [
        { src: '/images/Applivation-phone-ats.png', alt: 'Applivation autofilling an ATS job application' },
        { src: '/images/Applivation-phone-confirm.png', alt: 'Applivation review and confirm screen' },
      ],
    },
  },

  {
    id: 'sourceprep',
    status: 'live',
    name: 'SourcePrep',
    tag: '[ Mac • Win ]',
    icon: '/SourcePrep-Logo2.png',
    url: 'https://sourceprep.io',
    tagline: 'Gives AI coding tools a map of your codebase.',
    blurb: 'SourcePrep indexes your code on your own machine, tracing imports and call chains into a graph. AI coding tools query it over MCP and get the parts a task needs instead of whole files.',
    bullets: [
      'Semantic search on local ONNX embeddings',
      'Open source under Apache 2.0',
      '3–20× structural compression',
    ],
    cardOverlay: true,
    mockup: {
      type: 'desktop-browser',
      title: 'prep-dashboard',
      screens: [
        // BUGFIX (bundled): public/ has Prep-ss1.png / Prep-ss2.png (no "Source"
        // prefix). The pre-refactor JSX referenced /SourcePrep-ss1.png which 404'd.
        { src: '/Prep-ss1.png', alt: 'SourcePrep Screen 1' },
        { src: '/Prep-ss2.png', alt: 'SourcePrep Screen 2' },
      ],
    },
  },

  {
    id: 'homecolab',
    status: 'live',
    name: 'HomeColab',
    tag: '[ iOS ]',
    icon: '/HomeColab-logo.png',
    url: 'https://homecolab.app',
    tagline: 'Find a Home... Together.',
    blurb: 'Paste a listing from Zillow, Redfin or Realtor.com and HomeColab turns it into a card you both vote on. Your agent gets one daily summary instead of a stream of texts.',
    bullets: [
      'Alignment score for homes you both like',
      'Private notes and boards for favorites',
      'Tag @realtor to bring in your agent',
    ],
    mockup: {
      type: 'dual-phone-image',
      phones: [
        {
          cells: [
            { cellClass: 'h-1/2 w-full flex items-center justify-center bg-void', src: 'https://homecolab.app/screenshots/SS_01_the_list_.png', alt: 'HomeColab Screen 1' },
            { cellClass: 'h-1/2 w-full flex items-center justify-center bg-void', src: 'https://homecolab.app/screenshots/SS_09_Rank-Compare2.png', alt: 'HomeColab Screen 3' },
          ],
        },
        {
          cells: [
            { cellClass: 'h-1/2 w-full flex items-center justify-center bg-void', src: 'https://homecolab.app/screenshots/SS_02_webview-details.png', alt: 'HomeColab Screen 2' },
            { cellClass: 'h-1/2 w-full flex flex-col items-center justify-center bg-void', src: 'https://homecolab.app/screenshots/SS_10_Rank-OurFavs.png', alt: 'HomeColab Screen 4' },
          ],
        },
      ],
    },
  },

  // HIDDEN (2026-09-21): DinnerVision parked, not removed — uncomment this
  // entry to restore the panel, the footer SystemIndex row, and its nav
  // sub-stop in one move (everything derives from `panels`). Keep it after
  // HomeColab to preserve the original ordering.
  /*
  {
    id: 'dinnervision',
    status: 'live',
    name: 'DinnerVision',
    tag: '[ iOS / MOBILE ]',
    icon: '/DinnerVision_v2.png',
    url: 'https://dinner.vision',
    tagline: 'Turn what you have into what you can cook.',
    blurb: 'An intelligent mobile app designed to eliminate decision fatigue. Harnessing the power of computer vision, it instantly transforms the random ingredients in your fridge into delicious, actionable meal ideas.',
    blurbCompact: 'A mobile app that eliminates decision fatigue — computer vision turns the random ingredients in your fridge into actionable meal ideas.',
    bullets: [
      'Camera-First Ingredient Detection',
      'Smart Pantry Assumptions',
      'Custom Recipe Generation',
    ],
    mockup: {
      type: 'dual-phone-placeholder',
      phones: [
        {
          cells: [
            { cellClass: 'h-1/2 w-full bg-gradient-to-t from-void to-[#201005] flex items-center justify-center p-4', labelClass: 'font-mono flex-col flex text-center text-[10px] text-[#E58D57]', emoji: '📸', label: 'SCAN' },
            { cellClass: 'h-1/2 w-full bg-[#050508] border-t border-white/5 flex items-center justify-center p-4', labelClass: 'font-mono text-[10px] text-telemetry', label: 'RECIPE' },
          ],
        },
        {
          cells: [
            { cellClass: 'h-1/2 w-full bg-gradient-to-b from-void to-[#111118] flex items-center justify-center p-4', labelClass: 'font-mono text-[10px] text-telemetry', label: 'AI MATCH' },
            { cellClass: 'h-1/2 w-full bg-[#030305] border-t border-white/5 flex flex-col items-center justify-center p-4', labelClass: 'font-mono text-[10px] text-signal mb-3', label: 'COOK MODE', barClass: 'w-full h-8 rounded-md bg-signal/10 border border-signal/20' },
          ],
        },
      ],
    },
  },
  */

  {
    id: 'debatehaus',
    status: 'live',
    name: 'DebateHaus',
    tag: '[ Web App ]',
    icon: '/DebateHaus_LogoColor.png',
    url: 'https://debate.haus',
    tagline: 'Video debates with rules both sides agree on first.',
    blurb: 'Two people settle the topic and the format, then record in a private studio with on-screen timers. DebateHaus publishes the debate to both of their profiles.',
    bullets: [
      'Timed opening statements and rebuttals',
      'Built-in scheduling for both sides',
      'Viewers vote on each argument',
    ],
    mockup: {
      type: 'dual-phone-placeholder',
      phones: [
        {
          cells: [
            { cellClass: 'h-1/2 w-full bg-gradient-to-t from-void to-[#101030] flex items-center justify-center p-4', labelClass: 'font-mono flex-col flex text-center text-[10px] text-[#8B949E]', emoji: '🎙️', label: 'INVITE' },
            { cellClass: 'h-1/2 w-full bg-[#050508] border-t border-white/5 flex items-center justify-center p-4', labelClass: 'font-mono text-[10px] text-telemetry', label: 'RECORDING' },
          ],
        },
        {
          cells: [
            { cellClass: 'h-1/2 w-full bg-gradient-to-b from-void to-[#111118] flex items-center justify-center p-4', labelClass: 'font-mono text-[10px] text-telemetry', label: 'TERMS' },
            { cellClass: 'h-1/2 w-full bg-[#030305] border-t border-white/5 flex flex-col items-center justify-center p-4', labelClass: 'font-mono text-[10px] text-ice mb-3', label: 'PUBLISHED', barClass: 'w-full h-12 rounded-lg bg-gradient-to-r from-void to-white/5 border border-white/5' },
          ],
        },
      ],
    },
  },
];

export default panels;