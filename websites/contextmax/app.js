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

function renderInlineCode(text) {
  const parts = String(text ?? '').split(/`([^`\n]+)`/g);
  if (parts.length === 1) return esc(text);
  return parts
    .map((part, idx) =>
      idx % 2 === 1 ? `<code class="desktop-inline-code">${esc(part)}</code>` : esc(part),
    )
    .join('');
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
 * Claude Desktop MCP Workflow Demo (claudeDesktopDemo)
 * ------------------------------------------------------------------------ */
const DEMO_USER_PROMPT = 'Grep shows zero callers for verify_webhook_token — safe to delete?';
const DEMO_THOUGHT_IMPACT =
  'prep_impact · webhooks/compat.py alias verify_sig → workers/webhook_retry.py, billing/sync.py';
const DEMO_THOUGHT_OBSERVE =
  'prep_observe · [STALE] rotation note (webhooks/compat.py edited since saved) · 9s ›';
const DEMO_RESPONSE =
  "Not safe yet. Grep misses the alias: `webhooks/compat.py` re-exports `verify_webhook_token` as `verify_sig`, and two background jobs still call it — `workers/webhook_retry.py` and `billing/sync.py`.\n\nA recorded note also guards this path: \"Keep legacy verifier during key rotation for queued 72h retries.\" It's flagged [STALE] because `webhooks/compat.py` changed since it was saved.\n\nSafe plan: point both jobs at `verify_v2_signature` with a fallback window, let the retry queue drain, then delete `verify_webhook_token`.";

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

  function renderCompletedState() {
    clearTimers();
    runToken += 1;
    composerEl.textContent = 'How can I help you today?';
    composerEl.classList.remove('is-typing');
    sendBtnEl.classList.remove('is-ready');
    replayBtn.textContent = 'Play';

    messagesEl.innerHTML = `
      <div class="desktop-user-row">
        <div class="desktop-user-bubble">${esc(DEMO_USER_PROMPT)}</div>
      </div>
      <div class="desktop-thought">${esc(DEMO_THOUGHT_IMPACT)}</div>
      <div class="desktop-thought">${esc(DEMO_THOUGHT_OBSERVE)}</div>
      <div class="desktop-assistant">${renderInlineCode(DEMO_RESPONSE)}</div>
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
          composerEl.textContent = 'How can I help you today?';
          composerEl.classList.remove('is-typing');
          sendBtnEl.classList.remove('is-ready');
          showUserAndThinking(token);
        }, 320);
      }
    }, 24);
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
    const suffix = seconds > 0 ? ` ${seconds}s ›` : ' ›';
    activity.querySelector('.desktop-activity-label').textContent = `${label}${suffix}`;
  }

  function showUserAndThinking(token) {
    messagesEl.innerHTML = `
      <div class="desktop-user-row">
        <div class="desktop-user-bubble">${esc(DEMO_USER_PROMPT)}</div>
      </div>
    `;
    showActivity('Thinking', 0);

    scheduleTimeout(() => {
      if (token !== runToken) return;
      showActivity('Using prep_impact: tracing verify_webhook_token callers', 2);
    }, 650);

    scheduleTimeout(() => {
      if (token !== runToken) return;
      const activity = messagesEl.querySelector('.desktop-activity');
      if (activity) activity.remove();
      const thought1 = document.createElement('div');
      thought1.className = 'desktop-thought';
      thought1.textContent = DEMO_THOUGHT_IMPACT;
      messagesEl.appendChild(thought1);
      showActivity('Using prep_observe: checking recorded notes', 5);
    }, 2200);

    scheduleTimeout(() => {
      if (token !== runToken) return;
      const activity = messagesEl.querySelector('.desktop-activity');
      if (activity) activity.remove();
      const thought2 = document.createElement('div');
      thought2.className = 'desktop-thought';
      thought2.textContent = DEMO_THOUGHT_OBSERVE;
      messagesEl.appendChild(thought2);
      streamAssistantResponse(token);
    }, 3700);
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
      assistantEl.innerHTML = renderInlineCode(slice);
      messagesEl.scrollTop = messagesEl.scrollHeight;
      if (charIdx >= DEMO_RESPONSE.length) {
        window.clearInterval(streamTimer);
        assistantEl.innerHTML = renderInlineCode(DEMO_RESPONSE);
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
  return { full: f.subq_run, capped: f.capped_run || null };
}

function renderHeroLedger(data) {
  const runs = flagshipRuns(data);
  if (!runs) return;

  const full = runs.full;
  const s = full.subq_totals;
  const capped = runs.capped;
  const largestRequest =
    s.largest_request_tokens ||
    Math.max(0, ...full.stages.filter((st) => st.is_subq).map((st) => st.max_prompt_tokens || 0));
  const cappedLargest = capped
    ? capped.subq_totals?.largest_request_tokens ||
      Math.max(0, ...(capped.stages || []).filter((st) => st.is_subq).map((st) => st.max_prompt_tokens || 0))
    : 0;

  document.getElementById('hero-ledger-caption').textContent =
    `${full.project_name || 'SourcePrep'} · ${fmtInt.format(full.files_indexed)} files · 15-stage build · ${Math.round(full.wall_minutes)} min`;

  document.getElementById('hero-ledger-rows').innerHTML = `
    <div class="ledger-row">
      <dt>Largest Savant prompt</dt>
      <dd>${fmtInt.format(largestRequest)} tok</dd>
    </div>
    <div class="ledger-row">
      <dt>Requests over 128K</dt>
      <dd>${fmtInt.format(s.requests_over_128k ?? 0)} of ${fmtInt.format(s.calls)}</dd>
    </div>
    <div class="ledger-row">
      <dt>Total Savant input</dt>
      <dd>${fmtTokens(s.prompt_tokens)} tok (${s.cache_hit_pct}% cached)</dd>
    </div>
    ${capped ? `
    <div class="ledger-row">
      <dt>Same build capped at 128K</dt>
      <dd>${fmtTokens(cappedLargest)} tok largest</dd>
    </div>` : ''}
  `;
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
