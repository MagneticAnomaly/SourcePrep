"use client";

import type { CSSProperties } from 'react';
import { useState, useEffect, useRef, useCallback } from 'react';
import type { CliScript, CliEvent } from './cli-types';
import { TOOL_TITLES } from './mcp-display';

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
  accentMuted: '#E8C5B5',   // desaturated terracotta — idle send button
  green: '#5A9A6E',
};

interface ChatItem {
  id: number;
  kind: 'user' | 'assistant' | 'thought';
  text: string;
}

/* --------------------------------------------------------------------------
 * Line icons — thin-stroke (1.5px), rounded caps, muted warm gray.
 * Matches Claude Desktop's icon set: pencil-square (new chat), search,
 * attachment, mic, up-arrow send.
 * ------------------------------------------------------------------------ */
function Icon({ d, size = 16, className = '', style }: { d: string; size?: number; className?: string; style?: CSSProperties }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      className={`shrink-0 ${className}`}
      style={style}
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d={d} />
    </svg>
  );
}

const ICON_PATHS = {
  /** Pencil inside a rounded square — "new chat" */
  newChat: 'M12 3H7a4 4 0 0 0-4 4v10a4 4 0 0 0 4 4h10a4 4 0 0 0 4-4v-5M18.375 2.625a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.375-9.375Z',
  /** Magnifier — search */
  search: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16ZM21 21l-4.35-4.35',
  /** Plain plus — composer's left button */
  plus: 'M12 5v14M5 12h14',
  /** Microphone */
  mic: 'M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3ZM19 10v2a7 7 0 0 1-14 0v-2M12 19v3',
  /** Up arrow — send */
  arrowUp: 'M12 19V5M5 12l7-7 7 7',
};

/** Render paired inline `code` spans; during streaming treat an unclosed trailing tick as an active code pill so backticks never flash. */
function renderInlineCode(text: string, streaming = false) {
  if (streaming) {
    const segments = text.split('`');
    if (segments.length === 1) return text;
    return segments.map((part, idx) =>
      idx % 2 === 1 ? (
        part ? (
          <code
            key={idx}
            className="font-mono text-[12.5px] px-1 py-0.5 rounded"
            style={{ backgroundColor: '#EFECE3', color: C.text }}
          >
            {part}
          </code>
        ) : null
      ) : (
        part
      )
    );
  }
  const parts = text.split(/`([^`\n]+)`/g);
  if (parts.length === 1) return text;
  return parts.map((part, idx) =>
    idx % 2 === 1 ? (
      <code
        key={idx}
        className="font-mono text-[12.5px] px-1 py-0.5 rounded"
        style={{ backgroundColor: '#EFECE3', color: C.text }}
      >
        {part}
      </code>
    ) : (
      part
    )
  );
}

/**
 * AnimatedDesktop — the Claude Desktop-style playback engine.
 *
 * Renders a CliScript as a polished desktop app conversation: user asks a
 * plain question, SourcePrep's MCP work stays invisible behind the
 * three-dot pulse (Desktop's only in-progress indicator), and Claude
 * answers in warm sans-serif prose grounded in the files it just read.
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
  const [thinkSeconds, setThinkSeconds] = useState(0);
  const [isRunning] = useState(autoPlay);

  const itemIdRef = useRef(0);
  const processedIdxRef = useRef(-1);
  const scrollRef = useRef<HTMLDivElement>(null);
  const thinkStartRef = useRef<number | null>(null);
  const nextId = useCallback(() => ++itemIdRef.current, []);

  // Live seconds counter — ticks while the dots are up (thinking + tool
  // calls), freezing the moment the response starts streaming.
  const dotsUp = phase === 'thinking' || mcpActive !== null;
  useEffect(() => {
    if (!dotsUp) return;
    if (thinkStartRef.current === null) thinkStartRef.current = Date.now();
    const interval = setInterval(() => {
      setThinkSeconds(Math.floor((Date.now() - (thinkStartRef.current ?? Date.now())) / 1000));
    }, 500);
    return () => clearInterval(interval);
  }, [dotsUp]);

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
          setThinkSeconds(0);
          thinkStartRef.current = null;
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
        // Desktop's three-dot thinking pulse with its live "Thinking" label.
        thinkStartRef.current = Date.now();
        setThinkSeconds(0);
        setPhase('thinking');
        const timer = setTimeout(() => {
          setPhase('idle');
          advance();
        }, event.durationMs);
        return () => clearTimeout(timer);
      }

      case 'tool_call': {
        // Desktop surfaces MCP use as "Using <server>: <Tool Title>" with
        // a per-call seconds counter — the dots keep pulsing beneath it.
        thinkStartRef.current = Date.now();
        setThinkSeconds(0);
        setMcpActive({
          label: `Using prep: ${TOOL_TITLES[event.tool] ?? event.tool}`,
        });
        const timer = setTimeout(() => advance(), event.durationMs);
        return () => clearTimeout(timer);
      }

      case 'tool_result': {
        // Desktop renders no tool-result lines, and the dots keep pulsing
        // between background calls — only the response replaces them.
        advance();
        break;
      }

      case 'agent_output': {
        // The dots stop and the last activity label freezes into the dim
        // line above the response, exactly as Desktop renders it.
        const total = Math.max(1, Math.floor((Date.now() - (thinkStartRef.current ?? Date.now())) / 1000));
        if (mcpActive) {
          commitItem({ kind: 'thought', text: `${mcpActive.label} ${total}s ›` });
        }
        setMcpActive(null);
        thinkStartRef.current = null;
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
            <Icon d={ICON_PATHS.newChat} size={15} style={{ color: C.text }} />
            New chat
          </button>
        </div>
        <div className="flex-1 px-2 space-y-0.5 overflow-hidden">
          <div className="flex items-center gap-1.5 px-3 pt-2 pb-1">
            <Icon d={ICON_PATHS.search} size={13} style={{ color: C.textMuted }} />
            <span className="text-[11px] font-medium" style={{ color: C.textMuted }}>Today</span>
          </div>
          {[
            currentScript.title && currentScript.title !== 'claude — desktop'
              ? currentScript.title
              : 'Save button spins forever',
            'Payment retry question',
            'Onboarding email',
          ].map((t, i) => (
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
            // assistant — plain prose on the ivory, no avatar, no chrome
            if (item.kind === 'thought') {
              return (
                <div key={item.id} className="text-[11.5px]" style={{ color: C.textMuted }}>
                  {item.text}
                </div>
              );
            }
            return (
              <div key={item.id}
                className="text-[13.5px] leading-[1.75] whitespace-pre-wrap"
                style={{ color: C.text, fontFamily: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif' }}
              >
                {renderInlineCode(item.text)}
              </div>
            );
          })}

          {/* Streaming response — same plain treatment */}
          {responding && (
            <div
              className="text-[13.5px] leading-[1.75] whitespace-pre-wrap"
              style={{ color: C.text, fontFamily: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif' }}
            >
              {renderInlineCode(streamText, true)}
            </div>
          )}

          {/* The dots — Desktop's only in-progress indicator. They pulse
              while Claude thinks and while SourcePrep's MCP tools run.
              The dots hang in the left margin, outside the text column;
              the activity label starts flush at the column edge. */}
          {(thinking || mcpActive) && (
            <div className="relative flex items-center py-1">
              <div className="absolute flex gap-1.5 items-center -left-7 top-1/2 -translate-y-1/2">
                {[0, 1, 2].map(i => (
                  <span
                    key={i}
                    className="w-[5px] h-[5px] rounded-full animate-bounce"
                    style={{ backgroundColor: C.accent, animationDelay: `${i * 160}ms`, animationDuration: '900ms' }}
                  />
                ))}
              </div>
              <span className="text-[11.5px]" style={{ color: C.textMuted }}>
                {(mcpActive?.label ?? 'Thinking') + (thinkSeconds > 0 ? ` ${thinkSeconds}s` : '')}
              </span>
              {mcpActive && <span className="text-[11.5px] ml-1" style={{ color: C.textMuted }}>›</span>}
            </div>
          )}
        </div>

        {/* Composer + status bar */}
        <div className="px-5 sm:px-10 pb-4 pt-1 shrink-0">
          <div
            className="flex items-center gap-2.5 rounded-2xl border px-3 py-2.5 shadow-sm"
            style={{ backgroundColor: C.composerBg, borderColor: C.border }}
          >
            <Icon d={ICON_PATHS.plus} size={17} style={{ color: C.textMuted }} />
            <div className="flex-1 text-[13px] truncate" style={{ color: composerText ? C.text : C.textMuted }}>
              {composerText || 'How can I help you today?'}
            </div>
            <div
              className="w-7 h-7 rounded-full flex items-center justify-center shrink-0 transition-colors"
              style={{ backgroundColor: composerText ? C.accent : C.accentMuted }}
            >
              <Icon d={ICON_PATHS.arrowUp} size={14} style={{ color: '#fff' }} />
            </div>
            <Icon d={ICON_PATHS.mic} size={16} style={{ color: C.textMuted }} />
          </div>
          {/* Status bar — model name, effort, mode, context icon */}
          <div className="flex items-center justify-center gap-4 pt-2.5 text-[11px]" style={{ color: C.textMuted }}>
            <span>Opus X.X High</span>
            <span className="w-1 h-1 rounded-full" style={{ backgroundColor: C.textMuted }} />
            <span>Auto</span>
            <span className="w-[9px] h-[9px] rounded-full shrink-0" style={{ backgroundColor: C.textMuted }} />
          </div>
        </div>
      </div>
    </div>
  );
}
