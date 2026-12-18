"use client";

import type { CSSProperties, ReactNode } from 'react';
import { useState, useEffect, useRef, useCallback } from 'react';
import type { CliScript, CliEvent } from './cli-types';
import { cleanToolTitle } from './mcp-display';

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
  border: '#E5E2DA',        // warm hairline
  borderSoft: '#EDEAE2',
  text: '#3D3D3A',          // warm near-black
  textStrong: '#1F1E1B',    // bold emphasis ink
  textMuted: '#8A887F',     // warm gray
  textDim: '#737168',       // secondary labels
  bubble: '#F0EEE7',        // user message bubble
  composerBg: '#FFFFFF',
  codeBg: '#EFECE3',
  codeText: '#9E472A',
  accent: '#D97757',        // Claude terracotta
  accentMuted: '#E8C5B5',   // desaturated terracotta — idle send button
  green: '#5A9A6E',
};

interface ChatItem {
  id: number;
  kind: 'user' | 'assistant' | 'thought';
  text: string;
}

interface McpActiveState {
  label: string;
  startedAt: number;
}

/* --------------------------------------------------------------------------
 * Line icons — thin-stroke (1.5px), rounded caps, muted warm gray.
 * ------------------------------------------------------------------------ */
function Icon({
  d,
  size = 16,
  className = '',
  style,
}: {
  d: string;
  size?: number;
  className?: string;
  style?: CSSProperties;
}) {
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
  /** Rounded rectangle with left sidebar divider — collapsed sidebar toggle */
  sidebarPanel: 'M3 7a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3V7ZM9 4v16',
  /** Downward chevron */
  chevronDown: 'M6 9l6 6 6-6',
  /** Plain plus — composer's left button */
  plus: 'M12 5v14M5 12h14',
  /** Microphone */
  mic: 'M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3ZM19 10v2a7 7 0 0 1-14 0v-2M12 19v3',
  /** Up arrow — send */
  arrowUp: 'M12 19V5M5 12l7-7 7 7',
};

/** Locate the closing `**` for a bold span on the same line, skipping over inline code spans. */
function findClosingBold(text: string, start: number): number {
  let i = start;
  while (i < text.length) {
    if (text[i] === '\n') return -1;
    if (text[i] === '`') {
      const closeTick = text.indexOf('`', i + 1);
      const nl = text.indexOf('\n', i + 1);
      if (closeTick !== -1 && (nl === -1 || closeTick < nl)) {
        i = closeTick + 1;
        continue;
      }
      return -1;
    }
    if (text[i] === '*' && text[i + 1] === '*') {
      return i;
    }
    i++;
  }
  return -1;
}

function renderInlineTokens(
  input: string,
  streaming: boolean,
  allowBold: boolean,
  keyPrefix: string,
): ReactNode[] {
  const nodes: ReactNode[] = [];
  let plain = '';
  let tokenIdx = 0;
  let i = 0;

  const flushPlain = () => {
    if (plain) {
      nodes.push(plain);
      plain = '';
    }
  };

  while (i < input.length) {
    const ch = input[i];

    if (ch === '`') {
      const closeTick = input.indexOf('`', i + 1);
      const nl = input.indexOf('\n', i + 1);
      if (closeTick !== -1 && (nl === -1 || closeTick < nl)) {
        flushPlain();
        const code = input.slice(i + 1, closeTick);
        if (code) {
          nodes.push(
            <code
              key={`${keyPrefix}-c-${tokenIdx++}`}
              className="font-mono text-[12px] px-1.5 py-0.5 rounded-[5px]"
              style={{ backgroundColor: C.codeBg, color: C.codeText }}
            >
              {code}
            </code>,
          );
        }
        i = closeTick + 1;
        continue;
      }

      if (streaming && nl === -1) {
        flushPlain();
        const code = input.slice(i + 1);
        if (code) {
          nodes.push(
            <code
              key={`${keyPrefix}-c-${tokenIdx++}`}
              className="font-mono text-[12px] px-1.5 py-0.5 rounded-[5px]"
              style={{ backgroundColor: C.codeBg, color: C.codeText }}
            >
              {code}
            </code>,
          );
        }
        i = input.length;
        break;
      }

      plain += ch;
      i++;
      continue;
    }

    if (allowBold && ch === '*' && input[i + 1] === '*') {
      const closeBold = findClosingBold(input, i + 2);
      if (closeBold !== -1) {
        flushPlain();
        const inner = input.slice(i + 2, closeBold);
        const childKey = `${keyPrefix}-b-${tokenIdx++}`;
        nodes.push(
          <strong key={childKey} className="font-semibold" style={{ color: C.textStrong }}>
            {renderInlineTokens(inner, false, false, childKey)}
          </strong>,
        );
        i = closeBold + 2;
        continue;
      }

      if (streaming && input.indexOf('\n', i + 2) === -1) {
        flushPlain();
        let inner = input.slice(i + 2);
        if (inner.endsWith('*')) {
          inner = inner.slice(0, -1);
        }
        if (inner) {
          const childKey = `${keyPrefix}-bs-${tokenIdx++}`;
          nodes.push(
            <strong key={childKey} className="font-semibold" style={{ color: C.textStrong }}>
              {renderInlineTokens(inner, true, false, childKey)}
            </strong>,
          );
        }
        i = input.length;
        break;
      }

      plain += '**';
      i += 2;
      continue;
    }

    // Hold a trailing lone `*` during streaming so `**` never flashes one asterisk first.
    if (allowBold && streaming && i === input.length - 1 && ch === '*') {
      i++;
      break;
    }

    plain += ch;
    i++;
  }

  flushPlain();
  return nodes;
}

/**
 * Render `**bold**` and coral-tinted inline `` `code` `` spans.
 * During streaming, unclosed trailing `` ` `` or `**` markers are styled immediately
 * so raw markdown syntax never flashes.
 */
function renderInlineFormatted(text: string, streaming = false): ReactNode {
  const nodes = renderInlineTokens(text, streaming, true, 'il');
  if (nodes.length === 0) return null;
  if (nodes.length === 1 && typeof nodes[0] === 'string') return nodes[0];
  return nodes;
}

/**
 * Render assistant prose blocks: blank-line paragraphs, bullet/numbered lists with
 * clean hanging indents, and fenced code blocks.
 */
function renderMarkdownBlocks(text: string, streaming = false): ReactNode {
  const lines = text.split('\n');
  const blocks: ReactNode[] = [];
  let blockIdx = 0;
  let idx = 0;

  while (idx < lines.length) {
    const line = lines[idx];

    if (/^\s*```/.test(line)) {
      let closeIdx = -1;
      for (let j = idx + 1; j < lines.length; j++) {
        if (/^\s*```/.test(lines[j])) {
          closeIdx = j;
          break;
        }
      }
      if (closeIdx !== -1 || streaming) {
        const end = closeIdx !== -1 ? closeIdx : lines.length;
        const codeContent = lines.slice(idx + 1, end).join('\n');
        blocks.push(
          <pre
            key={`pre-${blockIdx++}`}
            className="rounded-lg px-3 py-2 font-mono text-[12px] leading-relaxed overflow-x-auto"
            style={{ backgroundColor: C.codeBg, color: C.textStrong }}
          >
            <code>{codeContent}</code>
          </pre>,
        );
        idx = closeIdx !== -1 ? closeIdx + 1 : lines.length;
        continue;
      }
    }

    if (line.trim() === '') {
      idx++;
      continue;
    }

    const bulletMatch = line.match(/^\s*(?:[-•])\s+(.*)$/);
    if (bulletMatch) {
      const isLastLine = idx === lines.length - 1;
      blocks.push(
        <div key={`ul-${blockIdx++}`} className="flex items-baseline gap-2 pl-0.5">
          <span className="shrink-0 select-none" style={{ color: C.textDim }}>
            •
          </span>
          <div className="min-w-0 flex-1">
            {renderInlineFormatted(bulletMatch[1], streaming && isLastLine)}
          </div>
        </div>,
      );
      idx++;
      continue;
    }

    const numMatch = line.match(/^\s*(\d+\.)\s+(.*)$/);
    if (numMatch) {
      const isLastLine = idx === lines.length - 1;
      blocks.push(
        <div key={`ol-${blockIdx++}`} className="flex items-baseline gap-2 pl-0.5">
          <span className="shrink-0 tabular-nums font-medium select-none" style={{ color: C.textStrong }}>
            {numMatch[1]}
          </span>
          <div className="min-w-0 flex-1">
            {renderInlineFormatted(numMatch[2], streaming && isLastLine)}
          </div>
        </div>,
      );
      idx++;
      continue;
    }

    const paraLines: string[] = [line];
    let endIdx = idx;
    while (endIdx + 1 < lines.length) {
      const next = lines[endIdx + 1];
      if (
        next.trim() === '' ||
        /^\s*```/.test(next) ||
        /^\s*(?:[-•])\s+/.test(next) ||
        /^\s*\d+\.\s+/.test(next)
      ) {
        break;
      }
      paraLines.push(next);
      endIdx++;
    }
    const isLastBlock = endIdx === lines.length - 1;
    blocks.push(
      <p key={`p-${blockIdx++}`} className="whitespace-pre-wrap">
        {renderInlineFormatted(paraLines.join('\n'), streaming && isLastBlock)}
      </p>,
    );
    idx = endIdx + 1;
  }

  return blocks;
}

type RenderGroup =
  | { type: 'thought_group'; items: ChatItem[] }
  | { type: 'single'; item: ChatItem };

function groupChatItems(items: ChatItem[]): RenderGroup[] {
  const groups: RenderGroup[] = [];
  for (const item of items) {
    if (item.kind === 'thought') {
      const last = groups[groups.length - 1];
      if (last && last.type === 'thought_group') {
        last.items.push(item);
      } else {
        groups.push({ type: 'thought_group', items: [item] });
      }
    } else {
      groups.push({ type: 'single', item });
    }
  }
  return groups;
}

/**
 * AnimatedDesktop — collapsed-sidebar 2026 Claude Desktop playback engine.
 *
 * Renders a CliScript in a single-pane Marble light chat window: user prompts
 * appear in warm oat bubbles, SourcePrep MCP tool calls stack compactly above
 * the response, and Claude replies in structured sans-serif Markdown.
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
  const [mcpActive, setMcpActive] = useState<McpActiveState | null>(null);
  const [thinkSeconds, setThinkSeconds] = useState(0);

  const itemIdRef = useRef(0);
  const processedIdxRef = useRef(-1);
  const scrollRef = useRef<HTMLDivElement>(null);
  const thinkStartRef = useRef<number | null>(null);
  const mcpActiveRef = useRef<McpActiveState | null>(null);
  const timeoutsRef = useRef<Set<ReturnType<typeof setTimeout>>>(new Set());
  const intervalsRef = useRef<Set<ReturnType<typeof setInterval>>>(new Set());

  const nextId = useCallback(() => ++itemIdRef.current, []);

  const setMcp = useCallback((next: McpActiveState | null) => {
    mcpActiveRef.current = next;
    setMcpActive(next);
  }, []);

  const clearAllTimers = useCallback(() => {
    timeoutsRef.current.forEach(t => clearTimeout(t));
    timeoutsRef.current.clear();
    intervalsRef.current.forEach(i => clearInterval(i));
    intervalsRef.current.clear();
  }, []);

  const scheduleTimeout = useCallback((fn: () => void, ms: number) => {
    const t = setTimeout(() => {
      timeoutsRef.current.delete(t);
      fn();
    }, ms);
    timeoutsRef.current.add(t);
    return t;
  }, []);

  const scheduleInterval = useCallback((fn: () => void, ms: number) => {
    const i = setInterval(fn, ms);
    intervalsRef.current.add(i);
    return i;
  }, []);

  const clearTrackedInterval = useCallback((i: ReturnType<typeof setInterval>) => {
    clearInterval(i);
    intervalsRef.current.delete(i);
  }, []);

  // Clean up timers on unmount or script rotation
  useEffect(() => {
    return () => clearAllTimers();
  }, [clearAllTimers, currentScriptIdx]);

  // Live seconds counter — ticks while dots are up (thinking + tool calls)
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
    setMcp(null);
    setThinkSeconds(0);
    thinkStartRef.current = null;
    itemIdRef.current = 0;
    processedIdxRef.current = -1;
  }, [currentScriptIdx, setMcp]);

  // Main event loop
  useEffect(() => {
    if (!autoPlay || !currentScript) return;
    if (phase === 'composing' || phase === 'thinking' || phase === 'responding') return;

    if (currentEventIdx >= currentScript.events.length) {
      const hasMoreScripts = allScripts.length > 1;
      const shouldContinue = hasMoreScripts || currentScript.loop !== false;
      if (shouldContinue) {
        const timer = setTimeout(() => {
          setItems([]);
          setComposerText('');
          setStreamText('');
          setMcp(null);
          setThinkSeconds(0);
          thinkStartRef.current = null;
          itemIdRef.current = 0;
          processedIdxRef.current = -1;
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
  }, [currentEventIdx, currentScriptIdx, autoPlay, phase]);

  function commitItem(item: Omit<ChatItem, 'id'>) {
    setItems(prev => [...prev, { ...item, id: nextId() }]);
  }

  function commitActiveMcp() {
    const prev = mcpActiveRef.current;
    if (!prev) return;
    const elapsed = Math.max(1, Math.round((Date.now() - prev.startedAt) / 1000));
    commitItem({ kind: 'thought', text: `${prev.label} ${elapsed}s ›` });
    setMcp(null);
  }

  function processEvent(event: CliEvent) {
    switch (event.type) {
      case 'user_input': {
        setPhase('composing');
        setComposerText('');
        let charIdx = 0;
        const interval = scheduleInterval(() => {
          charIdx++;
          setComposerText(event.text.slice(0, charIdx));
          if (charIdx >= event.text.length) {
            clearTrackedInterval(interval);
            scheduleTimeout(() => {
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
        thinkStartRef.current = Date.now();
        setThinkSeconds(0);
        setPhase('thinking');
        scheduleTimeout(() => {
          setPhase('idle');
          advance();
        }, event.durationMs);
        break;
      }

      case 'tool_call': {
        // Commit any previous active MCP call so multi-tool history stacks cleanly.
        commitActiveMcp();
        const now = Date.now();
        thinkStartRef.current = now;
        setThinkSeconds(0);
        setMcp({
          label: `Using prep: ${cleanToolTitle(event.tool)}`,
          startedAt: now,
        });
        scheduleTimeout(() => advance(), event.durationMs);
        break;
      }

      case 'tool_result': {
        advance();
        break;
      }

      case 'agent_output': {
        commitActiveMcp();
        thinkStartRef.current = null;
        setPhase('responding');
        setStreamText('');
        let charIdx = 0;
        const interval = scheduleInterval(() => {
          charIdx++;
          setStreamText(event.text.slice(0, charIdx));
          if (charIdx >= event.text.length) {
            clearTrackedInterval(interval);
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
        advance();
        break;

      case 'pause': {
        scheduleTimeout(() => advance(), event.durationMs);
        break;
      }

      case 'clear':
        setItems([]);
        setMcp(null);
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
  const threadTitle =
    currentScript.title && currentScript.title !== 'claude — desktop'
      ? currentScript.title
      : 'Claude';
  const renderGroups = groupChatItems(items);

  return (
    <div
      className={`w-full h-[520px] rounded-2xl overflow-hidden border shadow-xl shadow-black/10 flex flex-col ${className}`}
      style={{
        backgroundColor: C.windowBg,
        borderColor: C.border,
        fontFamily: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif',
      }}
    >
      {/* Collapsed-sidebar top header bar */}
      <div
        className="h-10 border-b px-4 flex items-center gap-3 shrink-0"
        style={{ borderColor: C.borderSoft }}
      >
        <div className="flex items-center gap-1.5 shrink-0" aria-hidden>
          <span className="w-[11px] h-[11px] rounded-full bg-[#FF5F57]" />
          <span className="w-[11px] h-[11px] rounded-full bg-[#FEBC2E]" />
          <span className="w-[11px] h-[11px] rounded-full bg-[#28C840]" />
        </div>
        <Icon d={ICON_PATHS.sidebarPanel} size={15} style={{ color: C.textMuted }} />
        <div className="flex items-center gap-1 min-w-0">
          <span className="text-[12.5px] font-medium truncate" style={{ color: C.text }}>
            {threadTitle}
          </span>
          <Icon d={ICON_PATHS.chevronDown} size={12} style={{ color: C.textMuted }} />
        </div>
      </div>

      {/* Conversation */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 sm:px-8 py-3 sm:py-4 space-y-2 sm:space-y-3">
        {renderGroups.map(group => {
          if (group.type === 'thought_group') {
            return (
              <div key={`tg-${group.items[0].id}`} className="space-y-1">
                {group.items.map(thought => (
                  <div
                    key={thought.id}
                    className="flex items-center gap-1.5 text-[11.5px] leading-snug"
                    style={{ color: C.textDim }}
                  >
                    <span
                      className="w-1.5 h-1.5 rounded-full shrink-0"
                      style={{ backgroundColor: C.border }}
                      aria-hidden
                    />
                    <span>{thought.text}</span>
                  </div>
                ))}
              </div>
            );
          }

          const { item } = group;
          if (item.kind === 'user') {
            return (
              <div key={item.id} className="flex justify-end">
                <div
                  className="max-w-[88%] sm:max-w-[85%] rounded-2xl rounded-br-md px-3.5 py-1.5 text-[13px] sm:px-4 sm:py-2 sm:text-[13.5px] leading-snug"
                  style={{ backgroundColor: C.bubble, color: C.text }}
                >
                  {renderInlineFormatted(item.text, false)}
                </div>
              </div>
            );
          }

          return (
            <div
              key={item.id}
              className="text-[13px] sm:text-[13.5px] leading-[1.46] sm:leading-[1.58] space-y-1.5 sm:space-y-2"
              style={{
                color: C.text,
                fontFamily: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif',
              }}
            >
              {renderMarkdownBlocks(item.text, false)}
            </div>
          );
        })}

        {/* Streaming response */}
        {responding && (
          <div
            className="text-[13px] sm:text-[13.5px] leading-[1.46] sm:leading-[1.58] space-y-1.5 sm:space-y-2"
            style={{
              color: C.text,
              fontFamily: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif',
            }}
          >
            {renderMarkdownBlocks(streamText, true)}
          </div>
        )}

        {/* Mobile-safe inline pulsing dots */}
        {(thinking || mcpActive) && (
          <div className="flex items-center gap-2 py-0.5">
            <div className="flex gap-1 items-center shrink-0" aria-hidden>
              {[0, 1, 2].map(i => (
                <span
                  key={i}
                  className="w-[5px] h-[5px] rounded-full motion-safe:animate-bounce"
                  style={{
                    backgroundColor: C.accent,
                    animationDelay: `${i * 160}ms`,
                    animationDuration: '900ms',
                  }}
                />
              ))}
            </div>
            <span className="text-[11.5px]" style={{ color: C.textDim }}>
              {(mcpActive?.label ?? 'Thinking') +
                (thinkSeconds > 0 ? ` ${thinkSeconds}s` : '') +
                (mcpActive ? ' ›' : '')}
            </span>
          </div>
        )}
      </div>

      {/* 2026 Two-Tier Composer */}
      <div className="px-4 sm:px-7 pb-3 pt-1 shrink-0">
        <div
          className="rounded-2xl border px-3.5 pt-2.5 pb-2 shadow-sm"
          style={{ backgroundColor: C.composerBg, borderColor: C.border }}
        >
          <div
            className="min-h-[20px] text-[13px] leading-snug line-clamp-2"
            style={{ color: composerText ? C.text : C.textMuted }}
          >
            {composerText || 'Reply to Claude...'}
          </div>
          <div className="mt-2 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 shrink-0">
              <Icon d={ICON_PATHS.plus} size={16} style={{ color: C.textMuted }} />
              <span
                className="inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-[11px] whitespace-nowrap shrink-0"
                style={{ backgroundColor: C.windowBg, color: C.textDim }}
              >
                <span
                  className="w-[6px] h-[6px] rounded-full shrink-0"
                  style={{ backgroundColor: C.green }}
                  aria-hidden
                />
                <span>SourcePrep</span>
              </span>
            </div>
            <div className="flex items-center gap-2.5 shrink-0">
              <span
                className="inline-flex items-center gap-1 text-[11.5px] whitespace-nowrap shrink-0"
                style={{ color: C.textDim }}
              >
                <span>Sonnet 4.6</span>
                <Icon d={ICON_PATHS.chevronDown} size={11} style={{ color: C.textMuted }} />
              </span>
              <Icon d={ICON_PATHS.mic} size={15} style={{ color: C.textMuted }} />
              <div
                className="w-7 h-7 rounded-full flex items-center justify-center shrink-0 transition-colors"
                style={{ backgroundColor: composerText ? C.accent : C.accentMuted }}
                aria-hidden
              >
                <Icon d={ICON_PATHS.arrowUp} size={14} style={{ color: '#fff' }} />
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
