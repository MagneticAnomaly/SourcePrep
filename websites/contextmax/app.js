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

function tierToSuffix(label) {
  if (label.includes('4M')) return '4m';
  if (label.includes('1M')) return '1m';
  return '128k';
}

const tabControllers = new Map();

function setupTabs(tablist) {
  const tabs = Array.from(tablist.querySelectorAll('[role="tab"]'));
  const group = tablist.dataset.tabgroup;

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

    if (group === 'ladder') {
      const suffix = targetTab.id.replace('tab-ladder-', '');
      document.querySelectorAll('[data-beam-tier]').forEach((btn) => {
        const isActive = btn.dataset.beamTier === suffix;
        btn.classList.toggle('is-active', isActive);
        btn.setAttribute('aria-pressed', String(isActive));
      });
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

  const controller = { group, activate };
  if (group) tabControllers.set(group, controller);
  return controller;
}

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

// The SourcePrep self-index runs (full window and 128K control), once both are captured.
function flagshipRuns(data) {
  const f = data.flagship;
  if (!f || f.status !== 'complete' || !f.subq_run) return null;
  return { full: f.subq_run, capped: f.capped_run || null };
}

function renderFlagshipLedger(data, runs) {
  const full = runs.full;
  const s = full.subq_totals;
  const c = runs.capped ? runs.capped.subq_totals : null;

  document.getElementById('hero-ledger-caption').textContent =
    `${full.project_name} · ${fmtInt.format(full.files_indexed)} files · 15 stages · ${Math.round(full.wall_minutes)} min`;

  document.getElementById('hero-ledger-rows').innerHTML = `
    <div class="ledger-row">
      <dt>Savant context window</dt>
      <dd>${fmtInt.format(data.meta.context_window)} tok</dd>
    </div>
    <div class="ledger-row">
      <dt>Largest single request</dt>
      <dd>${fmtInt.format(s.largest_request_tokens)} tok</dd>
    </div>
    <div class="ledger-row">
      <dt>Requests larger than a 128K window</dt>
      <dd>${fmtInt.format(s.requests_over_128k)} of ${fmtInt.format(s.calls)}</dd>
    </div>
    <div class="ledger-row">
      <dt>Savant input, whole build</dt>
      <dd>${fmtTokens(s.prompt_tokens)} tok (${s.cache_hit_pct}% cached)</dd>
    </div>
    <div class="ledger-row">
      <dt>Savant cost, 15-stage build</dt>
      <dd>$${s.cost_usd.toFixed(2)}</dd>
    </div>
    ${c ? `
    <div class="ledger-row">
      <dt>Same build, Savant capped at 128K</dt>
      <dd>${fmtTokens(c.largest_request_tokens)} tok largest &middot; $${c.cost_usd.toFixed(2)}</dd>
    </div>` : ''}
  `;

  const costCell = document.getElementById('arch-cost-cell');
  if (costCell) {
    costCell.innerHTML =
      `One build (<strong>$${s.cost_usd.toFixed(2)}</strong> of Savant on ${fmtInt.format(full.files_indexed)} files). MCP lookups after it spend no Savant tokens`;
  }
}

function renderHeroLedger(data) {
  const runs = flagshipRuns(data);
  if (runs) {
    renderFlagshipLedger(data, runs);
    return;
  }

  const fb = data.frozen_benchmark;
  const subq = fb.subq_run.subq_totals;
  const gc = fb.grounding_comparison;

  const clusteringStage = fb.subq_run.stages.find((s) => s.stage === 'clustering' && s.is_subq);
  const auditStage = fb.subq_run.stages.find((s) => s.stage === 'audit' && s.is_subq);
  const clusterPct = clusteringStage ? `${clusteringStage.cache_hit_pct}%` : `${subq.cache_hit_pct}%`;
  const auditPct = auditStage ? `${auditStage.cache_hit_pct}%` : `${subq.cache_hit_pct}%`;

  const caption = document.getElementById('hero-ledger-caption');
  caption.textContent = `${fb.repo_label} · ${subq.calls} Savant requests`;

  const rowsEl = document.getElementById('hero-ledger-rows');
  rowsEl.innerHTML = `
    <div class="ledger-row">
      <dt>Savant context window</dt>
      <dd>${fmtInt.format(data.meta.context_window)} tok</dd>
    </div>
    <div class="ledger-row">
      <dt>Full 15-stage SubQ build (0.8M frozen)</dt>
      <dd>$${subq.cost_usd.toFixed(2)} (${fb.subq_run.rate_limit_429_count} HTTP 429s)</dd>
    </div>
    <div class="ledger-row">
      <dt>Prefix cache reuse (clustering / audit)</dt>
      <dd>${clusterPct} / ${auditPct}</dd>
    </div>
    <div class="ledger-row">
      <dt>Audit cited-path existence</dt>
      <dd>${gc.audit_cited_path_accuracy_subq_pct}% (vs ${gc.audit_cited_path_accuracy_baseline_pct}%)</dd>
    </div>
  `;
}

function renderLadder(data) {
  const scope = data.sourceprep_scope;
  const f = data.flagship;
  const calloutEl = document.getElementById('live-flagship-callout');

  if (f && f.status === 'complete' && f.subq_run) {
    const subq = f.subq_run.subq_totals;
    const cappedSubq = f.capped_run ? f.capped_run.subq_totals : null;
    const largestRequest = Math.max(
      0,
      ...f.subq_run.stages.filter((s) => s.is_subq).map((s) => s.max_prompt_tokens || 0),
    );
    const badge = largestRequest
      ? `Verified capture · largest request ${fmtTokens(largestRequest)} tokens`
      : 'Verified capture';
    calloutEl.hidden = false;
    calloutEl.className = 'flagship-verified';
    calloutEl.innerHTML = `
      <div class="flagship-status-line">
        <strong>${esc(f.subq_run.project_name || 'SourcePrep Live Capture')}</strong>
        <span class="status-badge">${esc(badge)}</span>
      </div>
      <div class="flagship-metrics">
        <div class="metric-cell"><strong>${fmtTokens(subq.prompt_tokens)}</strong><span>Savant input tokens in ${fmtInt.format(subq.calls)} requests</span></div>
        <div class="metric-cell"><strong>${subq.cache_hit_pct}%</strong><span>of that input read from the prefix cache</span></div>
        <div class="metric-cell"><strong>$${subq.cost_usd.toFixed(2)}</strong><span>Savant cost of the build</span></div>
        <div class="metric-cell"><strong>${cappedSubq ? fmtTokens(cappedSubq.prompt_tokens) : 'N/A'}</strong><span>Savant input with the window capped at 128K</span></div>
      </div>
    `;
  } else {
    calloutEl.hidden = true;
    calloutEl.innerHTML = '';
  }

  const ranOn = f && f.subq_run && f.subq_run.files_indexed
    ? ` The two runs used a copy frozen at ${fmtInt.format(f.subq_run.files_indexed)} indexed files.`
    : '';
  document.getElementById('scope-summary-note').textContent =
    `The ladder is arithmetic on today's repository: ${fmtInt.format(scope.core_scope.files)} files, est. ${scope.core_scope.est_millions}M tokens of source.${ranOn}`;

  const ladder = [...scope.window_ladder].sort((a, b) => b.context_window - a.context_window);
  const coreTokens = scope.core_scope.est_tokens;

  const fractureEl = document.getElementById('fracture-stage');
  fractureEl.innerHTML = `
    <div class="fracture-header">
      <span>Select a window to see the parameters SourcePrep derives from it</span>
      <span>Source to read: est. ${scope.core_scope.est_millions}M tok (${fmtInt.format(scope.core_scope.files)} files)</span>
    </div>
    ${ladder.map((tier, idx) => {
      const suffix = tierToSuffix(tier.label);
      const isSubq = suffix === '4m';
      const passes = Math.max(1, tier.core_passes_needed);
      const fillPct = isSubq
        ? Math.min(100, Math.max(4, Math.round((coreTokens / tier.input_budget) * 1000) / 10))
        : 100;

      const cuts = [];
      if (passes > 1) {
        const cutCount = passes - 1;
        const cutWidth = passes >= 16 ? '2px' : '8px';
        for (let i = 1; i <= cutCount; i += 1) {
          const leftPct = (i / passes) * 100;
          cuts.push(`<span class="fracture-cut" aria-hidden="true" style="left:${leftPct.toFixed(3)}%;width:${cutWidth}"></span>`);
        }
      }

      const passSummary = `${passes === 1 ? 'fits in 1 request' : `needs ${passes} requests`} · ${fmtTokens(tier.input_budget)} input budget`;
      return `
        <button type="button" class="fracture-row ${idx === 0 ? 'is-active' : ''}" data-beam-tier="${suffix}" aria-pressed="${idx === 0 ? 'true' : 'false'}">
          <div class="fracture-meta">
            <span class="fracture-title">${esc(tier.label)}</span>
            <span class="fracture-summary">${passSummary}</span>
          </div>
          <div class="beam-track" role="img" aria-label="${esc(tier.label)}: ${passes} ${passes === 1 ? 'request' : 'requests'}">
            <div class="beam-fill ${isSubq ? 'is-subq' : ''}" style="transform:scaleX(${(fillPct / 100).toFixed(3)})"></div>
            ${cuts.join('')}
          </div>
          <p class="fracture-caption">${esc(tier.augmenter_visibility)} &middot; ${tier.group_max_size}-file group cap</p>
        </button>
      `;
    }).join('')}
  `;

  fractureEl.addEventListener('click', (event) => {
    const row = event.target.closest('[data-beam-tier]');
    if (!row) return;
    const suffix = row.dataset.beamTier;
    const tab = document.getElementById(`tab-ladder-${suffix}`);
    const ctrl = tabControllers.get('ladder');
    if (tab && ctrl) {
      ctrl.activate(tab);
    }
  });

  const panelsRoot = document.getElementById('ladder-panels');
  panelsRoot.innerHTML = ladder.map((tier, idx) => {
    const suffix = tierToSuffix(tier.label);
    return `
      <div role="tabpanel" id="panel-ladder-${suffix}" aria-labelledby="tab-ladder-${suffix}" ${idx === 0 ? 'tabindex="0"' : 'hidden'}>
        <dl class="ladder-grid" style="margin:0">
          <div class="ladder-stat">
            <dt>Context window / input budget</dt>
            <dd>${fmtInt.format(tier.context_window)} / ${fmtInt.format(tier.input_budget)}</dd>
          </div>
          <div class="ladder-stat">
            <dt>Requests to read ${scope.core_scope.est_millions}M tokens of source</dt>
            <dd>${tier.core_passes_needed} ${tier.core_passes_needed === 1 ? 'request' : 'requests'}</dd>
          </div>
          <div class="ladder-stat">
            <dt>Catalogue file depth (augmenter.py)</dt>
            <dd>${esc(tier.augmenter_visibility)}</dd>
          </div>
          <div class="ladder-stat">
            <dt>Group reasoning cap</dt>
            <dd>${tier.group_max_size} files / ${tier.group_summary_chars} chars</dd>
          </div>
        </dl>
      </div>
    `;
  }).join('');
}

function renderTelemetry(data) {
  const runs = flagshipRuns(data);
  const run = runs ? runs.full : data.frozen_benchmark.subq_run;
  const tbody = document.getElementById('telemetry-tbody');

  const rowsHtml = run.stages.map((st) => `
    <tr class="${st.is_subq ? 'is-subq' : ''}">
      <td>${esc(st.stage)}</td>
      <td class="mono">${esc(st.model)}</td>
      <td class="num">${fmtInt.format(st.calls)}</td>
      <td class="num">${fmtInt.format(st.prompt_tokens)}</td>
      <td class="num">${fmtInt.format(st.cached_tokens)} (${st.cache_hit_pct}%)</td>
      <td class="num">${fmtInt.format(st.completion_tokens)} (${fmtInt.format(st.reasoning_tokens)})</td>
      <td class="num">${st.cost_usd > 0 ? `$${st.cost_usd.toFixed(4)}` : 'plan'}</td>
    </tr>
  `).join('');

  const subq = run.subq_totals;
  const all = run.all_totals;
  tbody.innerHTML = rowsHtml + `
    <tr class="totals-row">
      <td>SubQ Savant subtotal</td>
      <td class="mono">subq-savant-1.4</td>
      <td class="num">${fmtInt.format(subq.calls)}</td>
      <td class="num">${fmtInt.format(subq.prompt_tokens)}</td>
      <td class="num">${fmtInt.format(subq.cached_tokens)} (${subq.cache_hit_pct}%)</td>
      <td class="num">${fmtInt.format(subq.completion_tokens)} (${fmtInt.format(subq.reasoning_tokens)})</td>
      <td class="num">$${subq.cost_usd.toFixed(4)}</td>
    </tr>
    <tr class="totals-row">
      <td>All slots combined</td>
      <td class="mono">4 slots</td>
      <td class="num">${fmtInt.format(all.calls)}</td>
      <td class="num">${fmtInt.format(all.prompt_tokens)}</td>
      <td class="num">${fmtInt.format(all.cached_tokens)}</td>
      <td class="num">${fmtInt.format(all.completion_tokens)} (${fmtInt.format(all.reasoning_tokens)})</td>
      <td class="num">$${subq.cost_usd.toFixed(4)} + flat plan</td>
    </tr>
  `;

  document.getElementById('telemetry-footnote').textContent = runs
    ? `Wall time: ${run.wall_minutes} min · ${fmtInt.format(subq.calls)} Savant requests · Zero-output stages: ${run.zero_output_stages.length}. The other model slots ran on a flat-rate plan, so their cost reads "plan".`
    : `Wall time: ${run.wall_minutes} min · 429 rate-limit rejections: ${run.rate_limit_429_count} · Zero-output stages: ${run.zero_output_stages.length}. Note: 3 streams stopped at legacy character caps had no usage record.`;
  if (!runs) {
    document.getElementById('telemetry-rail-copy').textContent =
      `Per-stage usage from the ${data.frozen_benchmark.repo_label} build, with subq-savant-1.4 in the Deep reasoning slot.`;
  }

  const subqStages = run.stages.filter((s) => s.is_subq && s.prompt_tokens > 0);
  document.getElementById('cache-chart').innerHTML = `
    <div class="cache-legend">
      <span><i class="swatch swatch-cached" aria-hidden="true"></i>Cached prefix reads ($0.01 / 1M)</span>
      <span><i class="swatch swatch-uncached" aria-hidden="true"></i>Uncached input ($0.10 / 1M)</span>
    </div>
    ${subqStages.map((s) => `
      <div class="bar-row">
        <span class="bar-label">${esc(s.stage)}</span>
        <div class="stacked-track" role="img" aria-label="${esc(s.stage)}: ${s.cache_hit_pct}% cached">
          <div class="stacked-cached" style="width:${s.cache_hit_pct}%"></div>
        </div>
        <span class="bar-value">${s.cache_hit_pct}%</span>
      </div>
    `).join('')}
  `;
}

function renderAtlasContent(text) {
  const blocks = String(text || '').split(/\n{2,}/).map((b) => b.trim()).filter(Boolean);
  const parsed = blocks.map((block) => {
    const match = block.match(/^([A-Z][A-Z0-9 /&-]{1,28}):\s*([\s\S]+)$/);
    return match ? { label: match[1], body: match[2].trim() } : null;
  });

  if (parsed.length > 0 && parsed.every(Boolean)) {
    return `
      <dl class="atlas-ledger">
        ${parsed.map((item) => `
          <div class="atlas-entry">
            <dt>${esc(item.label)}</dt>
            <dd>${esc(item.body)}</dd>
          </div>
        `).join('')}
      </dl>
    `;
  }

  return `<div class="atlas-prose">${esc(text)}</div>`;
}

function renderArtifacts(data) {
  const art = data.artifacts;
  document.getElementById('artifacts-note').textContent = art.note;

  document.getElementById('art-atlas-body').innerHTML = `
    <div class="atlas-meta">
      <span>Files: <strong>${fmtInt.format(art.atlas.file_count)}</strong></span>
      <span>Modules: <strong>${fmtInt.format(art.atlas.module_count)}</strong></span>
      <span>Characters: <strong>${fmtInt.format(art.atlas.char_count)}</strong></span>
      <span>Segments: <strong>${esc((art.atlas.segments || []).join(', '))}</strong></span>
    </div>
    ${renderAtlasContent(art.atlas.content)}
  `;

  document.getElementById('art-concepts-body').innerHTML = `
    <div class="item-list">
      ${art.concepts.map((c) => `
        <article class="item-block">
          <div class="item-head">
            <h4>${esc(c.title)}</h4>
            <span class="tag">${esc(c.category)} &middot; conf ${c.confidence ?? 'n/a'}</span>
          </div>
          <p class="item-body">${esc(c.content)}</p>
          <div class="anchor-row">
            ${c.anchors.map((a) => `<span class="anchor-chip">${esc(a.file)}${a.line_start ? `:${a.line_start}` : ''}</span>`).join('')}
          </div>
        </article>
      `).join('')}
    </div>
  `;

  document.getElementById('art-audit-body').innerHTML = `
    <div class="atlas-meta">
      <span>Total findings: <strong>${fmtInt.format(art.audit.total_finding_count)}</strong></span>
      <span>Warnings: <strong>${fmtInt.format(art.audit.severity_counts.warning || 0)}</strong></span>
      <span>Info: <strong>${fmtInt.format(art.audit.severity_counts.info || 0)}</strong></span>
    </div>
    <div class="item-list">
      ${art.audit.findings.map((f) => `
        <article class="item-block">
          <div class="item-head">
            <h4>${esc(f.title)}</h4>
            <span class="tag sev-${esc(f.severity)}">${esc(f.severity)} &middot; ${esc(f.analyzer)}</span>
          </div>
          <p class="item-body">${esc(f.description)}</p>
          <div class="anchor-row">
            ${f.file_paths.map((fp) => `<span class="anchor-chip">${esc(fp)}</span>`).join('')}
          </div>
        </article>
      `).join('')}
    </div>
  `;

  document.getElementById('art-mcp-body').innerHTML = `
    <div class="item-list">
      ${data.mcp_previews.map((m, idx) => `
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
      `).join('')}
    </div>
  `;
}

function renderBlindEval(data) {
  const b = data.blind_eval;
  document.getElementById('blind-metrics').innerHTML = `
    <div class="blind-card">
      <h3>Reviewer 1 (${esc(b.reviewer_1.model)})</h3>
      <p>Overall: <strong>${b.reviewer_1.overall_subq} SubQ</strong> / ${b.reviewer_1.overall_baseline} baseline / ${b.reviewer_1.overall_equal} equal</p>
      <p>Wrong statements: <strong>${b.reviewer_1.subq_wrong_rate_pct}%</strong> (${b.reviewer_1.subq_checked} checked) vs ${b.reviewer_1.baseline_wrong_rate_pct}% (${b.reviewer_1.baseline_checked})</p>
    </div>
    <div class="blind-card">
      <h3>Reviewer 2 (${esc(b.reviewer_2.model)})</h3>
      <p>Overall: <strong>${b.reviewer_2.overall_subq} SubQ</strong> / ${b.reviewer_2.overall_baseline} baseline / ${b.reviewer_2.overall_equal} equal</p>
      <p>Wrong statements: <strong>${b.reviewer_2.subq_wrong_rate_pct}%</strong> (${b.reviewer_2.subq_checked} checked) vs ${b.reviewer_2.baseline_wrong_rate_pct}% (${b.reviewer_2.baseline_checked})</p>
    </div>
    <div class="blind-card">
      <h3>Inter-reviewer agreement</h3>
      <p><strong>${esc(b.agreement_overall)}</strong> items agreed overall (zero opposite winners)</p>
      <p>${fmtInt.format(b.total_statements_checked)} total statements audited against raw source files.</p>
    </div>
  `;

  document.getElementById('blind-confound').textContent = `Methodological disclosure: ${b.confound_disclosure}`;
  document.getElementById('fixes-list').innerHTML = b.fixes_triggered
    .map((fx) => `<li><code>${esc(fx.commit)}</code> <strong>${esc(fx.title)}</strong>: ${esc(fx.detail)}</li>`)
    .join('');
}

async function init() {
  document.querySelectorAll('[role="tablist"]').forEach(setupTabs);
  setupCopyButtons();

  try {
    const resp = await fetch('./data/showcase_data.json');
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();

    renderHeroLedger(data);
    renderLadder(data);
    renderTelemetry(data);
    renderArtifacts(data);
    renderBlindEval(data);
  } catch (err) {
    const fractureEl = document.getElementById('fracture-stage');
    if (fractureEl) {
      fractureEl.innerHTML = `<p style="margin:0;color:var(--error)">Could not load <code>./data/showcase_data.json</code> (${esc(err.message)}). Serve <code>websites/contextmax</code> over HTTP (for example: <code>python3 -m http.server --directory websites/contextmax 8765</code>).</p>`;
    }
  }
}

init();
