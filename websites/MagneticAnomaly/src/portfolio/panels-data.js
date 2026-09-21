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
//     blurb (long — panel body only),
//     blurbCompact? (~2/3 trim of blurb — mobile body; omit to reuse blurb
//                   on mobile, e.g. SourcePrep where the full copy fits),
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
    tag: '[ MAC • LINUX • HOME ASSISTANT ]',
    tagMobile: '[ MAC • LINUX • H.A. ]',
    icon: '/Halbert-logo.svg',
    url: 'https://halbert.computer',
    tagline: 'The mind in your computer and the smart in your home.',
    blurb: 'Halbert bridges host management and home automation into one local intelligence. It speaks in first person as the machine itself — reading its own sensors, logs, and drives, saying what’s off before it becomes your problem, turning out the lights when you ask, and giving your AI tools MCP access to your systems, their configs, and their hardware.',
    blurbCompact: 'Halbert bridges host management and home automation into one local intelligence. It speaks as the machine itself — flagging what’s off before it’s your problem, turning out the lights when you ask, and giving your AI tools MCP access to its systems.',
    bullets: [
      'Proactive Triage Before It Becomes Your Problem',
      'Host Management + Home Automation, Bridged',
      'Native MCP Server for AI Tools',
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
    tag: '[ iCloud / iOS / MacOS ]',
    icon: '/Applivation-logo.png',
    url: 'https://applivation.app',
    tagline: 'Job applications made easy.',
    blurb: 'Applivation is an autofill for job applications. It maps your saved career history onto grueling ATS forms in seconds, syncs invisibly through iCloud, and never auto-submits — you review and confirm every field. Privacy-first across iPhone, iPad, and Mac, with no third-party accounts and zero data mining.',
    blurbCompact: 'Applivation is an autofill for job applications powered by iCloud much like your Passwords app. Your saved career history maps onto ATS forms in seconds. Data is synced across all your Apple devices via iCloud and never leaves your devices.',
    bullets: [
      'Autofill ATS Forms in Seconds',
      'iCloud Sync, Zero Data Mining',
      'Review & Confirm — Never Auto-Submits',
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
    tag: '[ Mac / Win / Linux ]',
    icon: '/SourcePrep-Logo2.png',
    url: 'https://sourceprep.io',
    tagline: 'The Context Engine for AI-Assisted Software Engineering.',
    blurb: 'SourcePrep bridges the gap between massive, complex codebases and LLMs by providing precise, graph-augmented context. It uses advanced AST parsing to trace dependencies, effectively fighting Context Bloat and reducing token costs.',
    // No blurbCompact — the full copy fits mobile, so both sizes share it.
    bullets: [
      'Native Semantic Search (Local ONNX)',
      'Code Graph & Trace Expansion',
      'Smart Token Compression (20:1 ratio)',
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
    blurb: 'HomeColab is the ultimate shared workspace for homebuyers and a silent intelligence engine for real estate agents. It replaces messy group texts and notification noise with a structured, intent-driven experience.',
    blurbCompact: 'HomeColab is a shared workspace for homebuyers and a silent intelligence engine for agents — no more messy group texts.',
    bullets: [
      'Universal Link Unfurling',
      'Partner Alignment & Heat Scores',
      'Smart Agent Briefings',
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
    tagline: 'Elevating the Digital Public Square.',
    blurb: 'A video-first platform engineered to elevate the quality of online conversation. Moving beyond toxic comment threads, DebateHaus offers a structured, purpose-built format for civil, good-faith debate between creators, intellectuals, and institutions.',
    blurbCompact: 'A video-first platform built to elevate online conversation — a structured format for civil, good-faith debate between creators, intellectuals, and institutions.',
    bullets: [
      'Structured Pre-Debate Negotiation',
      'Private Video Recording Environment',
      'Co-Creator Publishing & Engagement',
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