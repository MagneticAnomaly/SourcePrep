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

function setupTabs(tablist) {
  const tabs = Array.from(tablist.querySelectorAll('[role="tab"]'));
  const group = tablist.dataset.tabgroup;

  function activate(targetTab) {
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
    targetTab.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }

  tablist.addEventListener('click', (event) => {
    const btn = event.target.closest('[role="tab"]');
    if (btn && tablist.contains(btn)) {
      activate(btn);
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
      activate(tabs[nextIdx]);
    }
  });

  return { group, activate };
}

function renderHeroLedger(data) {
  const fb = data.frozen_benchmark;
  const subq = fb.subq_run.subq_totals;
  const gc = fb.grounding_comparison;

  const caption = document.getElementById('hero-ledger-caption');
  caption.textContent = `${fb.repo_label} · ${subq.calls} SubQ calls recorded`;

  const rowsEl = document.getElementById('hero-ledger-rows');
  rowsEl.innerHTML = `
    <div class="ledger-row">
      <dt>Savant context ceiling</dt>
      <dd>${fmtInt.format(data.meta.context_window)} tok</dd>
    </div>
    <div class="ledger-row">
      <dt>Full 15-stage SubQ cost (0.8M frozen)</dt>
      <dd>$${subq.cost_usd.toFixed(2)}</dd>
    </div>
    <div class="ledger-row">
      <dt>Prefix cache reuse (overall)</dt>
      <dd>${subq.cache_hit_pct}% (${fmtTokens(subq.cached_tokens)})</dd>
    </div>
    <div class="ledger-row">
      <dt>Audit cited-path existence</dt>
      <dd>${gc.audit_cited_path_accuracy_subq_pct}% (vs ${gc.audit_cited_path_accuracy_baseline_pct}%)</dd>
    </div>
  `;
}

function renderFlagship(data) {
  const f = data.flagship;
  const scope = data.sourceprep_scope;
  const panel = document.getElementById('flagship-panel');
  const noteEl = document.getElementById('flagship-status-note');

  if (f.status === 'complete' && f.subq_run) {
    noteEl.textContent = 'Live 4M vs 128K-capped self-index captures loaded from Phase 155 benchmarks.';
    const subq = f.subq_run.subq_totals;
    const capped = f.capped_run ? f.capped_run.all_totals : null;
    panel.innerHTML = `
      <div class="flagship-status-line">
        <strong>${esc(f.subq_run.project_name || 'SourcePrep Flagship')}</strong>
        <span class="status-badge">Verified Capture</span>
      </div>
      <div class="flagship-metrics">
        <div class="metric-cell"><strong>${fmtTokens(subq.prompt_tokens)}</strong><span>SubQ 4M input tokens</span></div>
        <div class="metric-cell"><strong>${subq.cache_hit_pct}%</strong><span>Prefix cache hit rate</span></div>
        <div class="metric-cell"><strong>$${subq.cost_usd.toFixed(2)}</strong><span>SubQ total run cost</span></div>
        <div class="metric-cell"><strong>${capped ? `${fmtInt.format(capped.calls)} calls` : 'N/A'}</strong><span>128K capped control</span></div>
      </div>
    `;
    return;
  }

  noteEl.textContent = 'Awaiting live 3.5M SourcePrep self-index capture; target scope and budget math are measured directly from git-tracked files.';
  panel.innerHTML = `
    <div class="flagship-status-line">
      <strong>${esc(f.target_repo)}</strong>
      <span class="status-badge pending">Pending Live 3.5M Run</span>
    </div>
    <p style="margin:0;font-size:0.9rem;color:var(--ink-muted)">${esc(f.note)}</p>
    <div class="flagship-metrics">
      <div class="metric-cell"><strong>${fmtInt.format(scope.core_scope.files)} files</strong><span>Core code &amp; docs scope</span></div>
      <div class="metric-cell"><strong>${scope.core_scope.est_millions}M tok</strong><span>Core est. tokens (~${scope.core_scope.megabytes} MB)</span></div>
      <div class="metric-cell"><strong>1 pass</strong><span>Fits Savant 3.57M input budget</span></div>
      <div class="metric-cell"><strong>32 passes</strong><span>Required at 128K window</span></div>
    </div>
  `;
}

function renderLadder(data) {
  const scope = data.sourceprep_scope;
  const ladder = scope.window_ladder;
  document.getElementById('scope-summary-note').textContent =
    `Measured core scope: ${fmtInt.format(scope.core_scope.files)} files, ${scope.core_scope.megabytes} MB (${fmtTokens(scope.core_scope.est_tokens)} est. tokens).`;

  const panelsRoot = document.getElementById('ladder-panels');
  const idMap = {
    '4M SubQ Savant': { panel: 'panel-ladder-4m', tab: 'tab-ladder-4m', hidden: false },
    '1M Frontier': { panel: 'panel-ladder-1m', tab: 'tab-ladder-1m', hidden: true },
    '128K Standard': { panel: 'panel-ladder-128k', tab: 'tab-ladder-128k', hidden: true },
  };

  panelsRoot.innerHTML = ladder.map((tier) => {
    const ids = idMap[tier.label];
    return `
      <div role="tabpanel" id="${ids.panel}" aria-labelledby="${ids.tab}" ${ids.hidden ? 'hidden' : 'tabindex="0"'}>
        <div class="ladder-grid">
          <div class="ladder-stat">
            <dt>Context window / input budget</dt>
            <dd>${fmtInt.format(tier.context_window)} / ${fmtInt.format(tier.input_budget)}</dd>
          </div>
          <div class="ladder-stat">
            <dt>Passes for 3.48M core repo</dt>
            <dd>${tier.core_passes_needed} ${tier.core_passes_needed === 1 ? 'single pass' : 'chunked passes'}</dd>
          </div>
          <div class="ladder-stat">
            <dt>Catalogue file depth (augmenter.py)</dt>
            <dd>${esc(tier.augmenter_visibility)}</dd>
          </div>
          <div class="ladder-stat">
            <dt>Group reasoning cap</dt>
            <dd>${tier.group_max_size} files / ${tier.group_summary_chars} chars</dd>
          </div>
        </div>
      </div>
    `;
  }).join('');

  const maxPasses = Math.max(...ladder.map((t) => t.core_passes_needed), 1);
  document.getElementById('ladder-bars').innerHTML = ladder.map((tier) => {
    const pct = Math.max(3, Math.round((tier.core_passes_needed / maxPasses) * 100));
    const isSubq = tier.label.includes('4M');
    return `
      <div class="bar-row">
        <span class="bar-label">${esc(tier.label)}</span>
        <div class="bar-track" role="img" aria-label="${esc(tier.label)}: ${tier.core_passes_needed} passes">
          <div class="bar-fill ${isSubq ? 'is-subq' : ''}" style="width:${pct}%"></div>
        </div>
        <span class="bar-value">${tier.core_passes_needed} ${tier.core_passes_needed === 1 ? 'pass' : 'passes'}</span>
      </div>
    `;
  }).join('');
}

function renderTelemetry(data) {
  const run = data.frozen_benchmark.subq_run;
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

  document.getElementById('telemetry-footnote').textContent =
    `Wall time: ${run.wall_minutes} min · 429 rate-limit rejections: ${run.rate_limit_429_count} · Zero-output stages: ${run.zero_output_stages.length}. Note: 3 streams stopped at legacy character caps had no usage record.`;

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
    <div class="atlas-prose">${esc(art.atlas.content)}</div>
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
      ${data.mcp_previews.map((m) => `
        <article class="item-block">
          <div class="item-head">
            <h4><code>${esc(m.tool)}</code></h4>
            <span class="tag">${esc(m.latency_note)}</span>
          </div>
          <p class="item-body">${esc(m.description)}</p>
          <pre class="code-block"><code>${esc(JSON.stringify(m.payload, null, 2))}</code></pre>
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

  try {
    const resp = await fetch('./data/showcase_data.json');
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();

    renderHeroLedger(data);
    renderFlagship(data);
    renderLadder(data);
    renderTelemetry(data);
    renderArtifacts(data);
    renderBlindEval(data);
  } catch (err) {
    const panel = document.getElementById('flagship-panel');
    if (panel) {
      panel.innerHTML = `<p style="margin:0;color:var(--error)">Could not load <code>./data/showcase_data.json</code> (${esc(err.message)}). Serve <code>websites/contextmax</code> over HTTP (for example: <code>python3 -m http.server --directory websites/contextmax 8765</code>).</p>`;
    }
  }
}

init();
