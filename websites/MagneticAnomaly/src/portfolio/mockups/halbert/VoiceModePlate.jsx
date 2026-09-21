// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2024-2026 Eric Bintner and Halbert Contributors
//
// The Halbert kiosk tablet — lifted from halbert.computer's intro stop
// (Halbert repo: sites/marketing/src/content/ui.jsx, `VoiceModePlate`).
//
// What travels unchanged from the marketing source:
//  - The device is a TRUE SCALE MODEL: authored once at 480x640 (every
//    internal px below is the exact value verified there) and fitted to the
//    frame with a single CSS scale, so layout never reflows — what fits at
//    480px fits identically at any render size.
//  - The mark is the real thing: the design system's Voice Mode loop
//    (listening, recognized, thinking, speaking) driven by the shared demo
//    voice — a purely synthetic energy signal, silent, no AudioContext.
//  - The status strip, the "Looking over what changed while you were out…"
//    caption, the touch-bar hints, the home indicator, and the platform line.
//
// Adaptations for this site (the only changes this file makes):
//  - The Halbert palette is pinned on `.voice-plate` in index.css (light-theme
//    token values from Halbert's shared-tokens/tokens.css), so the inline
//    var()/color-mix() references below stay byte-identical to the source.
//  - A hairline border on the device shell — the house device-frame treatment
//    (PhoneFrame / DesktopFrame use border-white/10). The marketing site
//    rests this dark device on bone paper; here it rests on the void card.
//  - `className` is accepted so the mockup variant sets the frame's width
//    (the width budget lives with the consumer, not in .voice-plate CSS).

import React, { useLayoutEffect, useRef } from 'react';
import { Mic, Keyboard } from 'lucide-react';
import { VoiceModeLoop } from './VoiceModeLoop';

export default function VoiceModePlate({ className = '' }) {
  const glassEdge = 'color-mix(in srgb, var(--color-canvas) 20%, transparent)';
  const frameRef = useRef(null);
  const deviceRef = useRef(null);

  useLayoutEffect(() => {
    const frame = frameRef.current;
    const device = deviceRef.current;
    if (!frame || !device) return;
    const fit = () => {
      const w = frame.clientWidth;
      if (w > 0) device.style.transform = `scale(${w / 480})`;
    };
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(frame);
    return () => ro.disconnect();
  }, []);

  return (
    <div ref={frameRef} className={`voice-plate relative ${className}`}>
      <div
        ref={deviceRef}
        className="voice-device relative"
        style={{
          width: 480,
          height: 640,
          padding: 20,
          borderRadius: 24,
          backgroundColor: 'var(--color-ink)',
          border: '1px solid rgba(255, 255, 255, 0.08)',
          boxShadow: 'var(--shadow-plate)',
          transformOrigin: 'top left',
        }}
      >
      <div
        className="voice-screen relative flex h-full w-full flex-col overflow-hidden"
        style={{
          borderRadius: 18,
          backgroundColor: 'color-mix(in srgb, var(--color-ink) 93%, var(--color-canvas))',
          border: `1px solid ${glassEdge}`,
        }}
      >
          {/* status strip */}
          <div
            className="flex items-center justify-between px-[30px] pt-[24px] text-[10px] font-mono uppercase tracking-[var(--tracking-label)]"
            style={{ color: 'color-mix(in srgb, var(--color-canvas) 55%, transparent)' }}
          >
            <span>Halbert</span>
            <span>10:47 AM</span>
          </div>

        {/* the mark — the Voice Mode loop (listening, recognized, thinking,
         * speaking), the same component the marketing kiosk and Storybook
         * show, playing the shared demo voice */}
        <div className="flex min-h-0 flex-1 items-center justify-center">
          <div className="aspect-square w-[52%]">
            <VoiceModeLoop size="100%" tone="accent" sensitivity={1.2} />
          </div>
        </div>

          {/* caption */}
          <p
            className="px-[38px] pb-[12px] text-center text-[11px] leading-snug"
            style={{ color: 'color-mix(in srgb, var(--color-canvas) 90%, transparent)' }}
          >
            Looking over what changed while you were out…
          </p>

          {/* touch-bar hint */}
          <div className="flex items-center justify-center gap-[10px] pb-[36px]">
            <span
              className="inline-flex items-center gap-[6px] rounded-full border px-[12px] py-[5px] text-[10px] font-medium"
              style={{
                color: 'var(--color-canvas)',
                borderColor: 'color-mix(in srgb, var(--color-accent) 45%, transparent)',
                backgroundColor: 'color-mix(in srgb, var(--color-accent) 16%, transparent)',
              }}
            >
              <Mic className="h-[12px] w-[12px]" aria-hidden="true" style={{ color: 'var(--color-accent)' }} />
              Tap to speak
            </span>
            <span
              className="inline-flex items-center gap-[6px] rounded-full border px-[12px] py-[5px] text-[10px] font-medium"
              style={{
                color: 'color-mix(in srgb, var(--color-canvas) 40%, transparent)',
                borderColor: glassEdge,
              }}
            >
              <Keyboard className="h-[12px] w-[12px]" aria-hidden="true" />
              Keyboard
            </span>
          </div>

          {/* home indicator */}
          <span
            className="absolute bottom-[10px] left-1/2 h-[3px] w-[26%] -translate-x-1/2 rounded-full"
            style={{ backgroundColor: 'color-mix(in srgb, var(--color-canvas) 35%, transparent)' }}
          />
        </div>
      </div>

      {/* platform line — absolutely placed below the frame so neither the
          device's fit-to-frame scale nor the slot's flow is affected at any
          viewport (color is handled by .voice-platform in index.css: bone on
          this site's dark card, where the source sets ink on bone paper). */}
      <div
        className="voice-platform absolute inset-x-0 text-center text-[13px] font-mono font-bold uppercase tracking-[0.2em] whitespace-nowrap"
        style={{ top: 'calc(100% + 10px)' }}
      >
        Mac • Linux • Home Assistant
      </div>
    </div>
  );
}