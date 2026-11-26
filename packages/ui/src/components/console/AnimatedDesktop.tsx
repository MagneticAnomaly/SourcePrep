"use client";

import { useState, useEffect, useRef, useCallback } from 'react';
import type { CliScript, CliEvent } from './cli-types';

export interface AnimatedDesktopProps {
  /** Single script. Backwards-compatible. */
  script?: CliScript;
  /** Sequence of scripts. When provided, rotates through them on each completion. */
  scripts?: CliScript[];
  className?: string;
  autoPlay?: boolean;
}

/* --------------------------------------------------------------------------
 * Claude Desktop palette — the warm "Marble" light theme.
 * ------------------------------------------------------------------------ */
const C = {
  windowBg: '#FAF9F5',      // ivory
  sidebarBg: '#F0EEE7',     // oat
  border: '#E5E2DA',        // warm hairline
  borderSoft: '#EDEAE2',
  text: '#3D3D3A',          // warm near-black
  textMuted: '#8A887F',    // warm gray
  bubble: '#F0EEE7',       // user message bubble
  composerBg: '#FFFFFF',
  accent: '#D97757',        // Claude terracotta
  accentDeep: '#C4633F',
  green: '#5A9A6E',
};

/** Claude's starburst logomark, simplified — tapered radial rays. */
function Spark({ size = 14, color = C.accent, className = '' }: { size?: number; color?: string; className?: string }) {
  const rays = Array.from({ length: 12 }, (_, i) => (i * 360) / 12);
  return (
    <svg width={size} height={size} viewBox="-10 -10 20 20" className={className} aria-hidden>
      {rays.map((deg) => (
        <path
          key={deg}
          d="M0 -1.4 L0.55 -7.2 L-0.55 -7.2 Z"
          fill={color}
          transform={`rotate(${deg})`}
        />
      ))}
    </svg>
  );
}

interface ChatItem {
  id: number;
  kind: 'user' | 'mcp' | 'assistant' | 'settled';
  /** user: message text; mcp: status label; assistant: response text; settled: result line */
  text: string;
}

/**
 * AnimatedDesktop — the Claude Desktop-style playback engine.
 *
 * Renders a CliScript as a polished desktop app conversation: user asks a
 * plain question, SourcePrep's MCP work shows as a quiet activity pill
 * (Desktop never renders the wire protocol — we honor that), and Claude
 * answers in warm serif prose grounded in the files it just read.
 */
export function AnimatedDesktop({
  script,
  scripts,
  className = '',
  autoPlay = true,
}: AnimatedDesktopProps) {
  const allScripts = scripts && scripts.length > 0 ? scripts : script ? [script] : [];
  const [currentScriptIdx, setCurrentScriptIdx] = useState(0);
  const safeScriptIdx = Math.min(currentScriptIdx, Math.max(0, allScripts.length - 1));
  const currentScript = allScripts[safeScriptIdx];

  const [items, setItems] = useState<ChatItem[]>([]);
  const [currentEventIdx, setCurrentEventIdx] = useState(0);
  const [phase, setPhase] = useState<'idle' | 'composing' | 'thinking' | 'responding'>('idle');
  const [composerText, setComposerText] = useState('');
  const [streamText, setStreamText] = useState('');
  const [mcpActive, setMcpActive] = useState<{ label: string } | null>(null);
  const [isRunning] = useState(autoPlay);

  const itemIdRef = useRef(0);
  const processedIdxRef = useRef(-1);
  const scrollRef = useRef<HTMLDivElement>(null);
  const nextId = useCallback(() => ++itemIdRef.current, []);

  // Auto-scroll the conversation pane
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [items, streamText, mcpActive, composerText]);

  // Reset on script rotation
  useEffect(() => {
    setItems([]);
    setComposerText('');
    setStreamText('');
    setMcpActive(null);
    itemIdRef.current = 0;
    processedIdxRef.current = -1;
  }, [currentScriptIdx]);

  // Main event loop
  useEffect(() => {
    if (!isRunning || !currentScript) return;
    if (phase === 'composing' || phase === 'thinking' || phase === 'responding') return;

    if (currentEventIdx >= currentScript.events.length) {
      const hasMoreScripts = allScripts.length > 1;
      const shouldContinue = hasMoreScripts || currentScript.loop !== false;
      if (shouldContinue) {
        const timer = setTimeout(() => {
          // Clear the conversation for the next loop — with a single
          // script the index never changes, so the rotation effect
          // (which also resets) never fires. Reset here too.
          setItems([]);
          setComposerText('');
          setStreamText('');
          setMcpActive(null);
          itemIdRef.current = 0;
          if (hasMoreScripts) setCurrentScriptIdx((p) => (p + 1) % allScripts.length);
          setCurrentEventIdx(0);
        }, currentScript.loopDelayMs ?? 6000);
        return () => clearTimeout(timer);
      }
      return;
    }

    if (processedIdxRef.current === currentEventIdx) return;
    processedIdxRef.current = currentEventIdx;

    const event = currentScript.events[currentEventIdx];
    processEvent(event);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentEventIdx, currentScriptIdx, isRunning, phase]);

  function commitItem(item: Omit<ChatItem, 'id'>) {
    setItems(prev => [...prev, { ...item, id: nextId() }]);
  }

  function processEvent(event: CliEvent) {
    switch (event.type) {
      case 'user_input': {
        // Type into the composer, then send.
        setPhase('composing');
        setComposerText('');
        let charIdx = 0;
        const interval = setInterval(() => {
          charIdx++;
          setComposerText(event.text.slice(0, charIdx));
          if (charIdx >= event.text.length) {
            clearInterval(interval);
            setTimeout(() => {
              commitItem({ kind: 'user', text: event.text });
              setComposerText('');
              setPhase('idle');
              advance();
            }, 450);
          }
        }, event.typingDelayMs ?? 28);
        break;
      }

      case 'agent_thinking': {
        // Desktop's three-dot thinking pulse.
        setPhase('thinking');
        const timer = setTimeout(() => {
          setPhase('idle');
          advance();
        }, event.durationMs);
        return () => clearTimeout(timer);
      }

      case 'tool_call': {
        // The SourcePrep activity pill — spinning while the MCP tool runs.
        setMcpActive({ label: event.statusText ?? 'consulting SourcePrep' });
        const timer = setTimeout(() => advance(), event.durationMs);
        return () => clearTimeout(timer);
      }

      case 'tool_result': {
        // Pill settles to a quiet "read these files" line.
        setMcpActive(null);
        commitItem({ kind: 'settled', text: event.text });
        advance();
        break;
      }

      case 'agent_output': {
        // Serif typewriter response.
        setPhase('responding');
        setStreamText('');
        let charIdx = 0;
        const interval = setInterval(() => {
          charIdx++;
          setStreamText(event.text.slice(0, charIdx));
          if (charIdx >= event.text.length) {
            clearInterval(interval);
            commitItem({ kind: 'assistant', text: event.text });
            setStreamText('');
            setPhase('idle');
            advance();
          }
        }, event.typewriterDelayMs ?? 14);
        break;
      }

      case 'turn_end':
      case 'file_open':
      case 'code_edit':
        // Nothing to render in the desktop surface.
        advance();
        break;

      case 'pause': {
        const timer = setTimeout(() => advance(), event.durationMs);
        return () => clearTimeout(timer);
      }

      case 'clear':
        setItems([]);
        advance();
        break;
    }
  }

  function advance() {
    setCurrentEventIdx(prev => prev + 1);
  }

  if (!currentScript) return null;

  const thinking = phase === 'thinking';
  const responding = phase === 'responding';

  return (
    <div
      className={`flex w-full h-[520px] rounded-2xl overflow-hidden border shadow-xl shadow-black/10 ${className}`}
      style={{ backgroundColor: C.windowBg, borderColor: C.border, fontFamily: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif' }}
    >
      {/* Sidebar */}
      <div
        className="hidden sm:flex w-[200px] shrink-0 flex-col border-r"
        style={{ backgroundColor: C.sidebarBg, borderColor: C.border }}
      >
        {/* Window controls — top-left of the window, over the sidebar */}
        <div className="flex items-center gap-1.5 px-4 pt-4 pb-3 shrink-0">
          <span className="w-[11px] h-[11px] rounded-full bg-[#FF5F57]" />
          <span className="w-[11px] h-[11px] rounded-full bg-[#FEBC2E]" />
          <span className="w-[11px] h-[11px] rounded-full bg-[#28C840]" />
        </div>
        <div className="px-3 pb-3">
          <button
            className="w-full flex items-center gap-2 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors"
            style={{ color: C.text }}
          >
            <span className="text-[16px] leading-none" style={{ color: C.accent }}>+</span>
            New chat
          </button>
        </div>
        <div className="flex-1 px-2 space-y-0.5 overflow-hidden">
          <div className="px-3 pt-2 pb-1 text-[11px] font-medium uppercase tracking-wide" style={{ color: C.textMuted }}>
            Today
          </div>
          {['Save button spins forever', 'Payment retry question', 'Onboarding email'].map((t, i) => (
            <div
              key={t}
              className="rounded-lg px-3 py-1.5 text-[12.5px] truncate"
              style={{
                backgroundColor: i === 0 ? '#E8E5DC' : 'transparent',
                color: i === 0 ? C.text : C.textMuted,
                fontWeight: i === 0 ? 500 : 400,
              }}
            >
              {t}
            </div>
          ))}
        </div>
        <div className="px-3 py-3 border-t flex items-center gap-2" style={{ borderColor: C.borderSoft }}>
          <div
            className="w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-semibold"
            style={{ backgroundColor: C.accent, color: '#fff' }}
          >
            E
          </div>
          <span className="text-[12px] truncate" style={{ color: C.textMuted }}>eric@my-project</span>
        </div>
      </div>

      {/* Main column */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Title bar */}
        <div className="h-11 flex items-center px-4 border-b shrink-0" style={{ borderColor: C.borderSoft }}>
          <div className="flex-1 text-center text-[12.5px] font-medium" style={{ color: C.textMuted }}>
            Claude
          </div>
          <div className="w-14" />
        </div>

        {/* Conversation */}
        <div ref={scrollRef} className="flex-1 overflow-y-auto px-5 sm:px-10 py-6 space-y-4">
          {items.map(item => {
            if (item.kind === 'user') {
              return (
                <div key={item.id} className="flex justify-end">
                  <div
                    className="max-w-[85%] rounded-2xl rounded-br-md px-4 py-2.5 text-[13.5px] leading-relaxed"
                    style={{ backgroundColor: C.bubble, color: C.text }}
                  >
                    {item.text}
                  </div>
                </div>
              );
            }
            if (item.kind === 'settled') {
              return (
                <div key={item.id} className="flex items-center gap-2 text-[12px]" style={{ color: C.textMuted }}>
                  <Spark size={11} color={C.accentDeep} />
                  <span>{item.text}</span>
                </div>
              );
            }
            // assistant
            return (
              <div key={item.id} className="flex gap-3">
                <div className="w-7 h-7 shrink-0 flex items-center justify-center mt-0.5">
                  <Spark size={13} />
                </div>
                <div
                  className="text-[13.5px] leading-[1.75] whitespace-pre-wrap max-w-[85%]"
                  style={{ color: C.text, fontFamily: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif' }}
                >
                  {item.text}
                </div>
              </div>
            );
          })}

          {/* Streaming response */}
          {responding && (
            <div className="flex gap-3">
              <div className="w-7 h-7 shrink-0 flex items-center justify-center mt-0.5">
                <Spark size={13} />
              </div>
              <div
                className="text-[13.5px] leading-[1.75] whitespace-pre-wrap max-w-[85%]"
                style={{ color: C.text, fontFamily: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif' }}
              >
                {streamText}
              </div>
            </div>
          )}

          {/* Thinking pulse */}
          {thinking && (
            <div className="flex gap-3 items-center">
              <div className="w-7 h-7 shrink-0 flex items-center justify-center">
                <Spark size={13} />
              </div>
              <div className="flex gap-1.5 items-center py-1">
                {[0, 1, 2].map(i => (
                  <span
                    key={i}
                    className="w-[5px] h-[5px] rounded-full animate-bounce"
                    style={{ backgroundColor: C.accent, animationDelay: `${i * 160}ms`, animationDuration: '900ms' }}
                  />
                ))}
              </div>
            </div>
          )}

          {/* SourcePrep activity pill */}
          {mcpActive && (
            <div className="flex gap-3">
              <div className="w-7" />
              <div
                className="inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-[12px] border"
                style={{ backgroundColor: C.bubble, borderColor: C.border, color: C.textMuted }}
              >
                <Spark size={11} />
                <span className="font-medium" style={{ color: C.text }}>SourcePrep</span>
                <span style={{ color: C.textMuted }}>·</span>
                <span className="italic">{mcpActive.label}</span>
                <span
                  className="inline-block w-[11px] h-[11px] rounded-full border-[1.5px] animate-spin"
                  style={{ borderColor: C.border, borderTopColor: C.accent, animationDuration: '700ms' }}
                />
              </div>
            </div>
          )}
        </div>

        {/* Connector chip + composer */}
        <div className="px-5 sm:px-10 pb-5 pt-1 shrink-0">
          <div className="flex justify-center mb-2.5">
            <div
              className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] border"
              style={{ backgroundColor: '#FFFFFF', borderColor: C.border, color: C.textMuted }}
            >
              <span className="w-[6px] h-[6px] rounded-full" style={{ backgroundColor: C.green }} />
              SourcePrep · my-project
            </div>
          </div>
          <div
            className="flex items-center gap-2 rounded-full border px-4 py-2.5 shadow-sm transition-shadow"
            style={{ backgroundColor: C.composerBg, borderColor: C.border }}
          >
            <span className="text-[15px] select-none" style={{ color: C.textMuted }}>+</span>
            <div className="flex-1 text-[13px] truncate" style={{ color: composerText ? C.text : C.textMuted }}>
              {composerText || 'How can I help you today?'}
            </div>
            <div
              className="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
              style={{ backgroundColor: composerText ? C.accent : C.border }}
            >
              <svg width="11" height="11" viewBox="0 0 12 12" fill="none">
                <path d="M6 1.5v9M2.5 6h7" stroke={composerText ? '#fff' : C.textMuted} strokeWidth="1.6" strokeLinecap="round" />
              </svg>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
