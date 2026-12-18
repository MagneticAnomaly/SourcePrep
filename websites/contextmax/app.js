const fmtInt = new Intl.NumberFormat('en-US');

function esc(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function fmtTokens(n) {
  const num = Number(n || 0);
  if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(2)}M`;
  if (num >= 1_000) return `${(num / 1_000).toFixed(1)}K`;
  return fmtInt.format(num);
}

function renderInlineBold(text, streaming = false) {
  const parts = String(text ?? '').split('**');
  if (parts.length === 1) return esc(text);
  const hasUnclosed = streaming && parts.length % 2 === 0;
  return parts
    .map((part, idx) => {
      const isLastUnclosed = hasUnclosed && idx === parts.length - 1;
      if (isLastUnclosed) return esc(part);
      if (idx % 2 === 1) return part ? `<strong>${esc(part)}</strong>` : '';
      return esc(part);
    })
    .join('');
}

function renderInlineMarkdown(text, streaming = false) {
  const parts = String(text ?? '').split('`');
  if (parts.length === 1) return renderInlineBold(text, streaming);
  const hasUnclosed = streaming && parts.length % 2 === 0;
  return parts
    .map((part, idx) => {
      if (idx % 2 === 1) {
        if (!part && hasUnclosed && idx === parts.length - 1) return '';
        return part ? `<code class="desktop-inline-code">${esc(part)}</code>` : '';
      }
      return renderInlineBold(part, streaming && idx === parts.length - 1);
    })
    .join('');
}

function renderMarkdown(text, streaming = false) {
  const lines = String(text ?? '').split('\n');
  const html = [];
  let listType = null;
  let paragraphLines = [];

  function flushParagraph() {
    if (paragraphLines.length === 0) return;
    html.push(`<p>${paragraphLines.map((l) => renderInlineMarkdown(l, streaming)).join('<br>')}</p>`);
    paragraphLines = [];
  }

  function closeList() {
    if (!listType) return;
    html.push(`</${listType}>`);
    listType = null;
  }

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      flushParagraph();
      closeList();
      continue;
    }

    const ulMatch = trimmed.match(/^[-*]\s+(.+)$/);
    const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);

    if (ulMatch) {
      flushParagraph();
      if (listType !== 'ul') {
        closeList();
        listType = 'ul';
        html.push('<ul>');
      }
      html.push(`<li>${renderInlineMarkdown(ulMatch[1], streaming)}</li>`);
    } else if (olMatch) {
      flushParagraph();
      if (listType !== 'ol') {
        closeList();
        listType = 'ol';
        html.push('<ol>');
      }
      html.push(`<li>${renderInlineMarkdown(olMatch[1], streaming)}</li>`);
    } else {
      closeList();
      paragraphLines.push(trimmed);
    }
  }

  flushParagraph();
  closeList();
  return html.join('');
}

/* --------------------------------------------------------------------------
 * Accessible ARIA Tablist
 * ------------------------------------------------------------------------ */
function setupTabs(tablist) {
  const tabs = Array.from(tablist.querySelectorAll('[role="tab"]'));

  function activate(targetTab, { scroll = false } = {}) {
    for (const tab of tabs) {
      const selected = tab === targetTab;
      tab.setAttribute('aria-selected', String(selected));
      const panelId = tab.dataset.target;
      const panel = document.getElementById(panelId);
      if (panel) {
        if (selected) {
          panel.removeAttribute('hidden');
          panel.setAttribute('tabindex', '0');
        } else {
          panel.setAttribute('hidden', '');
          panel.removeAttribute('tabindex');
        }
      }
    }

    if (scroll) {
      targetTab.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
  }

  tablist.addEventListener('click', (event) => {
    const btn = event.target.closest('[role="tab"]');
    if (btn && tablist.contains(btn)) {
      activate(btn, { scroll: true });
    }
  });

  tablist.addEventListener('keydown', (event) => {
    const current = document.activeElement;
    const idx = tabs.indexOf(current);
    if (idx === -1) return;

    let nextIdx = -1;
    if (event.key === 'ArrowRight') nextIdx = (idx + 1) % tabs.length;
    else if (event.key === 'ArrowLeft') nextIdx = (idx - 1 + tabs.length) % tabs.length;
    else if (event.key === 'Home') nextIdx = 0;
    else if (event.key === 'End') nextIdx = tabs.length - 1;

    if (nextIdx !== -1) {
      event.preventDefault();
      tabs[nextIdx].focus();
      activate(tabs[nextIdx], { scroll: true });
    }
  });
}

/* --------------------------------------------------------------------------
 * Copy-to-Clipboard Buttons
 * ------------------------------------------------------------------------ */
function setupCopyButtons() {
  const announcer = document.getElementById('copy-announcer');

  document.addEventListener('click', async (event) => {
    const btn = event.target.closest('.copy-btn');
    if (!btn) return;

    let text = '';
    if (btn.dataset.copyTarget) {
      const target = document.getElementById(btn.dataset.copyTarget);
      if (target) text = target.innerText;
    } else if (btn.dataset.copyJson !== undefined) {
      text = btn.dataset.copyJson;
    }
    if (!text) return;

    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const tmp = document.createElement('textarea');
      tmp.value = text;
      tmp.setAttribute('readonly', '');
      tmp.style.position = 'fixed';
      tmp.style.opacity = '0';
      document.body.appendChild(tmp);
      tmp.select();
      document.execCommand('copy');
      tmp.remove();
    }

    const original = btn.textContent;
    btn.textContent = 'Copied';
    btn.classList.add('is-copied');
    if (announcer) announcer.textContent = 'Copied snippet to clipboard.';
    window.setTimeout(() => {
      btn.textContent = original;
      btn.classList.remove('is-copied');
    }, 1600);
  });
}

/* --------------------------------------------------------------------------
 * Claude Desktop MCP Workflow Demo (uxInviteButtonSilentClickDemo)
 * ------------------------------------------------------------------------ */
const COMPOSER_PLACEHOLDER = 'Reply to Claude...';
const DEMO_USER_PROMPT =
  'Testers say the Invite teammate button looks clickable, does nothing when clicked, and shows no toast. Why is it silent?';
const DEMO_TOOL_ROWS = [
  { activeLabel: 'Using prep: Code Search', committedLabel: 'Using prep: Code Search 1s ›', durationMs: 900 },
  { activeLabel: 'Using prep: Impact Analysis', committedLabel: 'Using prep: Impact Analysis 1s ›', durationMs: 900 },
];
const DEMO_RESPONSE =
  'Two layers are out of sync across `InviteButton.tsx` and `sendInvite.ts`:\n\n1. **Silent early exit:** Clicking runs `useInviteFlow` into `sendInvite()`, which exits early at `seatsRemaining === 0` before `showToast()`.\n2. **Stale disabled check:** `InviteButton` only checks `isSubmitting`.\n\nDisable at the seat cap with `"All seats filled — manage plan"` helper copy.';

function setupDesktopDemo() {
  const messagesEl = document.getElementById('desktop-messages');
  const composerEl = document.getElementById('desktop-composer-input');
  const sendBtnEl = document.getElementById('desktop-send-btn');
  const replayBtn = document.getElementById('desktop-replay-btn');
  if (!messagesEl || !composerEl || !sendBtnEl || !replayBtn) return;

  const reducedMotionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  let runToken = 0;
  const activeTimers = [];

  function clearTimers() {
    while (activeTimers.length > 0) {
      const id = activeTimers.pop();
      window.clearTimeout(id);
      window.clearInterval(id);
    }
  }

  function scheduleTimeout(fn, ms) {
    const id = window.setTimeout(fn, ms);
    activeTimers.push(id);
    return id;
  }

  function scheduleInterval(fn, ms) {
    const id = window.setInterval(fn, ms);
    activeTimers.push(id);
    return id;
  }

  function ensureThoughtsStack() {
    let stack = messagesEl.querySelector('.desktop-thoughts');
    if (!stack) {
      stack = document.createElement('div');
      stack.className = 'desktop-thoughts';
      const activity = messagesEl.querySelector('.desktop-activity');
      if (activity) {
        messagesEl.insertBefore(stack, activity);
      } else {
        messagesEl.appendChild(stack);
      }
    }
    return stack;
  }

  function commitThoughtRow(text) {
    const stack = ensureThoughtsStack();
    const row = document.createElement('div');
    row.className = 'desktop-thought';
    row.textContent = text;
    stack.appendChild(row);
  }

  function renderCompletedState() {
    clearTimers();
    runToken += 1;
    composerEl.textContent = COMPOSER_PLACEHOLDER;
    composerEl.classList.remove('is-typing');
    sendBtnEl.classList.remove('is-ready');
    replayBtn.textContent = 'Play';

    messagesEl.innerHTML = `
      <div class="desktop-user-row">
        <div class="desktop-user-bubble">${esc(DEMO_USER_PROMPT)}</div>
      </div>
      <div class="desktop-thoughts">
        ${DEMO_TOOL_ROWS.map((row) => `<div class="desktop-thought">${esc(row.committedLabel)}</div>`).join('')}
      </div>
      <div class="desktop-assistant">${renderMarkdown(DEMO_RESPONSE, false)}</div>
    `;
  }

  function runAnimation() {
    clearTimers();
    const token = ++runToken;

    if (reducedMotionQuery.matches) {
      renderCompletedState();
      replayBtn.textContent = 'Replay';
      return;
    }

    replayBtn.textContent = 'Replay';
    messagesEl.innerHTML = '';
    composerEl.textContent = '';
    composerEl.classList.add('is-typing');
    sendBtnEl.classList.add('is-ready');

    let charIdx = 0;
    const typeTimer = scheduleInterval(() => {
      if (token !== runToken) return;
      charIdx += 2;
      composerEl.textContent = DEMO_USER_PROMPT.slice(0, charIdx);
      if (charIdx >= DEMO_USER_PROMPT.length) {
        window.clearInterval(typeTimer);
        scheduleTimeout(() => {
          if (token !== runToken) return;
          composerEl.textContent = COMPOSER_PLACEHOLDER;
          composerEl.classList.remove('is-typing');
          sendBtnEl.classList.remove('is-ready');
          showUserAndThinking(token);
        }, 280);
      }
    }, 22);
  }

  function showActivity(label, seconds) {
    let activity = messagesEl.querySelector('.desktop-activity');
    if (!activity) {
      activity = document.createElement('div');
      activity.className = 'desktop-activity';
      activity.innerHTML = `
        <span class="desktop-dots" aria-hidden="true">
          <span></span><span></span><span></span>
        </span>
        <span class="desktop-activity-label"></span>
      `;
      messagesEl.appendChild(activity);
    }
    const isTool = label !== 'Thinking';
    const timePart = seconds > 0 ? ` ${seconds}s` : '';
    const arrowPart = isTool ? ' ›' : '';
    activity.querySelector('.desktop-activity-label').textContent = `${label}${timePart}${arrowPart}`;
  }

  function showUserAndThinking(token) {
    messagesEl.innerHTML = `
      <div class="desktop-user-row">
        <div class="desktop-user-bubble">${esc(DEMO_USER_PROMPT)}</div>
      </div>
    `;
    showActivity('Thinking', 0);

    const [firstTool, secondTool] = DEMO_TOOL_ROWS;

    scheduleTimeout(() => {
      if (token !== runToken) return;
      showActivity(firstTool.activeLabel, 1);
    }, 600);

    scheduleTimeout(() => {
      if (token !== runToken) return;
      commitThoughtRow(firstTool.committedLabel);
      showActivity(secondTool.activeLabel, 1);
    }, 600 + firstTool.durationMs);

    scheduleTimeout(() => {
      if (token !== runToken) return;
      commitThoughtRow(secondTool.committedLabel);
      const activity = messagesEl.querySelector('.desktop-activity');
      if (activity) activity.remove();
      streamAssistantResponse(token);
    }, 600 + firstTool.durationMs + secondTool.durationMs);
  }

  function streamAssistantResponse(token) {
    const assistantEl = document.createElement('div');
    assistantEl.className = 'desktop-assistant';
    messagesEl.appendChild(assistantEl);

    let charIdx = 0;
    const streamTimer = scheduleInterval(() => {
      if (token !== runToken) return;
      charIdx += 6;
      const slice = DEMO_RESPONSE.slice(0, charIdx);
      assistantEl.innerHTML = renderMarkdown(slice, true);
      messagesEl.scrollTop = messagesEl.scrollHeight;
      if (charIdx >= DEMO_RESPONSE.length) {
        window.clearInterval(streamTimer);
        assistantEl.innerHTML = renderMarkdown(DEMO_RESPONSE, false);
      }
    }, 18);
  }

  replayBtn.addEventListener('click', () => {
    runAnimation();
  });

  if (reducedMotionQuery.matches) {
    renderCompletedState();
  } else {
    runAnimation();
  }
}

/* --------------------------------------------------------------------------
 * Data Hydration from showcase_data.json
 * ------------------------------------------------------------------------ */
function flagshipRuns(data) {
  const f = data.flagship;
  if (!f || f.status !== 'complete' || !f.subq_run) return null;
  return { full: f.subq_run };
}

function renderHeroLedger(data) {
  const runs = flagshipRuns(data);
  if (!runs) return;

  const full = runs.full;
  const s = full.subq_totals;
  const largestRequest =
    s.largest_request_tokens ||
    Math.max(0, ...full.stages.filter((st) => st.is_subq).map((st) => st.max_prompt_tokens || 0));
  const over256k = s.requests_over_256k ?? 10;
  const over1m = s.requests_over_1m ?? 4;
  const whole = (data.flagship.window_runs || []).find((r) => r.key === '4m_whole');
  const filesRow =
    whole && whole.audit_files_included
      ? `
    <div class="ledger-row">
      <dt>Source files in that prompt</dt>
      <dd>${auditFilesLabel(whole, true)}</dd>
    </div>`
      : '';

  document.getElementById('hero-ledger-caption').textContent =
    `${full.project_name || 'SourcePrep'} · ${fmtInt.format(full.files_indexed)} files · 15-stage build · ${Math.round(full.wall_minutes)} min`;

  document.getElementById('hero-ledger-rows').innerHTML = `
    <div class="ledger-row">
      <dt>Largest Savant prompt</dt>
      <dd>${fmtInt.format(largestRequest)} tok</dd>
    </div>${filesRow}
    <div class="ledger-row">
      <dt>Requests over 256K</dt>
      <dd>${fmtInt.format(over256k)} of ${fmtInt.format(s.calls)}</dd>
    </div>
    <div class="ledger-row">
      <dt>Requests over 1M</dt>
      <dd>${fmtInt.format(over1m)} of ${fmtInt.format(s.calls)} (all audit)</dd>
    </div>
    <div class="ledger-row">
      <dt>Total Savant input</dt>
      <dd>${fmtTokens(s.prompt_tokens)} tok (${s.cache_hit_pct}% cached)</dd>
    </div>
  `;
}

/* How many files a build's audit request held: "7, cut", "~680, cut" (an estimate), "1,071, whole". */
function auditFilesLabel(run, withTotal = false) {
  const shape = run.audit_mode === 'whole' ? 'whole' : 'cut';
  const count = run.audit_files_included
    ? fmtInt.format(run.audit_files_included)
    : run.audit_files_estimate
      ? `~${fmtInt.format(run.audit_files_estimate)}`
      : 'n/a';
  if (withTotal && run.audit_files_indexed) {
    return `${count} of ${fmtInt.format(run.audit_files_indexed)}, ${shape}`;
  }
  return `${count}, ${shape}`;
}

function renderWindowRuns(data) {
  const runs = (data.flagship && data.flagship.window_runs) || [];
  const head = document.getElementById('window-runs-head');
  const tbody = document.getElementById('window-runs-tbody');
  if (!head || !tbody || runs.length < 2) return;

  const cellClass = (run) => (run.key === '4m_whole' ? 'num cell-primary' : 'num');
  const indexed = runs.map((r) => r.audit_files_indexed).find(Boolean);
  const rows = [
    ['Largest audit request, tokens', (r) => fmtInt.format(r.audit_request_tokens)],
    ['Share of the window', (r) => `${r.audit_window_share_pct}%`],
    [
      indexed ? `Files in the audit request, of ${fmtInt.format(indexed)}` : 'Files in the audit request',
      (r) => auditFilesLabel(r),
    ],
    [
      "File lengths stated correctly / as a cut's length",
      (r) => `${r.file_lengths_correct ?? 'n/a'} / ${r.file_lengths_from_a_cut ?? 'n/a'}`,
    ],
    ['Line numbers cited in the reports', (r) => `${r.line_numbers_cited ?? 'n/a'}`],
    ['Gaps listed', (r) => fmtInt.format(r.gaps_listed)],
    ['Savant input, tokens', (r) => fmtTokens(r.savant_prompt_tokens)],
    ['Build wall time, minutes', (r) => `${Math.round(r.wall_minutes)}`],
  ];

  head.innerHTML =
    `<th scope="col">Same snapshot, <code>${esc(data.meta.model_id)}</code></th>` +
    runs.map((r) => `<th scope="col" class="num">${esc(r.label)}</th>`).join('');
  tbody.innerHTML = rows
    .map(
      ([label, cell]) => `
      <tr>
        <th scope="row">${esc(label)}</th>
        ${runs.map((r) => `<td class="${cellClass(r)}">${esc(cell(r))}</td>`).join('')}
      </tr>`,
    )
    .join('');
}

function renderTelemetry(data) {
  const runs = flagshipRuns(data);
  const run = runs ? runs.full : data.frozen_benchmark.subq_run;
  const subqStages = run.stages.filter((st) => st.is_subq && st.prompt_tokens > 0);
  const subq = run.subq_totals;
  const all = run.all_totals;
  const peakPrompt =
    subq.largest_request_tokens ||
    Math.max(0, ...subqStages.map((st) => st.max_prompt_tokens || 0));

  const tbody = document.getElementById('telemetry-tbody');
  const rowsHtml = subqStages
    .map(
      (st) => `
      <tr class="is-subq">
        <td>${esc(st.stage)}</td>
        <td class="num">${fmtInt.format(st.calls)}</td>
        <td class="num">${fmtInt.format(st.prompt_tokens)}</td>
        <td class="num">
          <div class="cached-cell">
            <span>${fmtInt.format(st.cached_tokens)} (${st.cache_hit_pct}%)</span>
            <span class="inline-cache-track" aria-hidden="true">
              <span class="inline-cache-fill" style="width:${st.cache_hit_pct}%"></span>
            </span>
          </div>
        </td>
        <td class="num">${fmtInt.format(st.max_prompt_tokens || 0)}</td>
        <td class="num">${fmtInt.format(st.completion_tokens)} (${fmtInt.format(st.reasoning_tokens)})</td>
      </tr>
    `,
    )
    .join('');

  tbody.innerHTML =
    rowsHtml +
    `
    <tr class="totals-row">
      <td>SubQ Savant total</td>
      <td class="num">${fmtInt.format(subq.calls)}</td>
      <td class="num">${fmtInt.format(subq.prompt_tokens)}</td>
      <td class="num">
        <div class="cached-cell">
          <span>${fmtInt.format(subq.cached_tokens)} (${subq.cache_hit_pct}%)</span>
          <span class="inline-cache-track" aria-hidden="true">
            <span class="inline-cache-fill" style="width:${subq.cache_hit_pct}%"></span>
          </span>
        </div>
      </td>
      <td class="num">${fmtInt.format(peakPrompt)}</td>
      <td class="num">${fmtInt.format(subq.completion_tokens)} (${fmtInt.format(subq.reasoning_tokens)})</td>
    </tr>
  `;

  const otherCalls = Math.max(0, (all.calls || 0) - (subq.calls || 0));
  const otherPrompt = Math.max(0, (all.prompt_tokens || 0) - (subq.prompt_tokens || 0));
  document.getElementById('telemetry-footnote').textContent =
    `Fast structural stages (inferred_edges, catalogue, and coordinator routing) ran on flat-rate Ollama cloud slots (${fmtInt.format(otherCalls)} calls, ${fmtTokens(otherPrompt)} input tokens) alongside Savant during the ${Math.round(run.wall_minutes)}-minute build.`;
}

function renderAtlasContent(text) {
  const blocks = String(text || '')
    .split(/\n{2,}/)
    .map((b) => b.trim())
    .filter(Boolean);
  const parsed = blocks.map((block) => {
    const match = block.match(/^([A-Z][A-Z0-9 /&-]{1,28}):\s*([\s\S]+)$/);
    return match ? { label: match[1], body: match[2].trim() } : null;
  });

  if (parsed.length > 0 && parsed.every(Boolean)) {
    return `
      <dl class="atlas-ledger">
        ${parsed
          .map(
            (item) => `
          <div class="atlas-entry">
            <dt>${esc(item.label)}</dt>
            <dd>${esc(item.body)}</dd>
          </div>
        `,
          )
          .join('')}
      </dl>
    `;
  }

  return `<div class="atlas-prose">${esc(text)}</div>`;
}

function renderConceptAnchor(anchor) {
  if (typeof anchor === 'string') return anchor;
  if (!anchor || typeof anchor !== 'object') return '';
  const file = anchor.file || anchor.file_path || '';
  return `${file}${anchor.line_start ? `:${anchor.line_start}` : ''}`;
}

function renderArtifacts(data) {
  const art = data.artifacts;
  document.getElementById('artifacts-note').textContent = art.note || '';

  document.getElementById('art-atlas-body').innerHTML = `
    <div class="atlas-meta">
      <span>Files: <strong>${fmtInt.format(art.atlas.file_count)}</strong></span>
      <span>Modules: <strong>${fmtInt.format(art.atlas.module_count)}</strong></span>
      <span>Characters: <strong>${fmtInt.format(art.atlas.char_count)}</strong></span>
      <span>Segments: <strong>${esc((art.atlas.segments || []).join(', '))}</strong></span>
    </div>
    ${renderAtlasContent(art.atlas.content)}
  `;

  const topConcepts = (art.concepts || []).slice(0, 3);
  document.getElementById('art-concepts-body').innerHTML = `
    <div class="item-list">
      ${topConcepts
        .map(
          (c) => `
        <article class="item-block">
          <div class="item-head">
            <h4>${esc(c.title)}</h4>
            <span class="tag">${esc(c.category)} &middot; conf ${c.confidence ?? 'n/a'}</span>
          </div>
          <p class="item-body">${esc(c.content)}</p>
          <div class="anchor-row">
            ${(c.anchors || [])
              .map(renderConceptAnchor)
              .filter(Boolean)
              .map((label) => `<span class="anchor-chip">${esc(label)}</span>`)
              .join('')}
          </div>
        </article>
      `,
        )
        .join('')}
    </div>
  `;

  const sev = art.audit.severity_counts || {};
  const topFindings = (art.audit.findings || []).slice(0, 3);
  document.getElementById('art-audit-body').innerHTML = `
    <div class="atlas-meta">
      <span>Total findings: <strong>${fmtInt.format(art.audit.total_finding_count)}</strong></span>
      <span>Critical: <strong>${fmtInt.format(sev.critical || 0)}</strong></span>
      <span>Warning: <strong>${fmtInt.format(sev.warning || 0)}</strong></span>
      <span>Info: <strong>${fmtInt.format(sev.info || 0)}</strong></span>
    </div>
    <div class="item-list">
      ${topFindings
        .map(
          (f) => `
        <article class="item-block">
          <div class="item-head">
            <h4>${esc(f.title)}</h4>
            <span class="tag sev-${esc(f.severity)}">${esc(f.severity)} &middot; ${esc(f.analyzer)}</span>
          </div>
          <p class="item-body">${esc(f.description)}</p>
          <div class="anchor-row">
            ${(f.file_paths || []).map((fp) => `<span class="anchor-chip">${esc(fp)}</span>`).join('')}
          </div>
        </article>
      `,
        )
        .join('')}
    </div>
  `;

  document.getElementById('art-mcp-body').innerHTML = `
    <div class="item-list">
      ${(data.mcp_previews || [])
        .map(
          (m, idx) => `
        <article class="item-block">
          <div class="item-head">
            <h4><code>${esc(m.tool)}</code></h4>
            <div class="item-head-actions">
              <span class="tag">${esc(m.latency_note)}</span>
              <button type="button" class="copy-btn" data-copy-target="mcp-payload-${idx}">Copy</button>
            </div>
          </div>
          <p class="item-body">${esc(m.description)}</p>
          <pre class="code-block" id="mcp-payload-${idx}"><code>${esc(JSON.stringify(m.payload, null, 2))}</code></pre>
        </article>
      `,
        )
        .join('')}
    </div>
  `;
}

async function init() {
  document.querySelectorAll('[role="tablist"]').forEach(setupTabs);
  setupCopyButtons();
  setupDesktopDemo();

  try {
    const resp = await fetch('./data/showcase_data.json');
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();

    renderHeroLedger(data);
    renderWindowRuns(data);
    renderTelemetry(data);
    renderArtifacts(data);
  } catch (err) {
    const tbody = document.getElementById('telemetry-tbody');
    if (tbody) {
      tbody.innerHTML = `<tr><td colspan="6" style="color:var(--error)">Could not load <code>./data/showcase_data.json</code> (${esc(err.message)}). Serve <code>websites/contextmax</code> over HTTP (for example: <code>python3 -m http.server --directory websites/contextmax 8765</code>).</td></tr>`;
    }
  }
}

init();
