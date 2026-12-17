import { AnimatedCLI, auditPrSanityCheckDemo } from '../../../components/cli-demos';
import { AnchorHeading } from '../../../components/AnchorHeading';
import { DemoAuditPanelWithFindings, DemoOpportunitiesWithItems } from '../../../components/demos';

export const metadata = {
  title: 'Codebase Audit — SourcePrep Docs',
  description: 'Run deterministic structural scans, 11 trace-graph analyzers, and optional LLM markdown synthesis via prep_audit and the audit pipeline stage.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <a href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </a>

        <h1 className="mt-6 text-4xl font-bold tracking-tight">
          Codebase Audit
        </h1>
        <p className="mt-4 text-xl text-text-muted">
          Structural codebase health checks powered by the trace graph — dependency cycles, hub bottlenecks, architecture findings, and prioritized opportunities built from existing index data.
        </p>

        <div className="mt-12 prose max-w-none">
          <AnchorHeading id="overview" level="h2">Overview</AnchorHeading>
          <p>
            Codebase Audit inspects your trace graph (nodes, edges, enrichments, module clusters, and atlas) to produce structured findings and optional LLM-written reports. The full audit runs as finalize pipeline stage <code>audit</code> (stage 14 of 15, after deep enrichment). When project auto-run is enabled (<code>config.auto_rebuild.enabled</code>) alongside <code>audit_config.auto_run_after_deep</code>, the audit stage runs automatically after deep enrichment completes. You can also run audits on demand through the dashboard Audit tab, the MCP <code>prep_audit</code> tool, or the REST stage-run endpoint.
          </p>
          <p className="mt-4">
            Findings are grouped into category tabs (Architecture, Quality, Coverage, Tech Debt), prioritized, and paired with concrete next actions so you can inspect issues or copy an MCP handoff command for your coding agent.
          </p>

          <div className="not-prose">
            <DemoAuditPanelWithFindings />
            <p className="text-xs text-text-subtle italic -mt-4">
              Live preview: Codebase Audit findings organized by severity and category.
            </p>
          </div>

          <div className="not-prose my-8 rounded-xl border border-border bg-surface p-6">
            <h3 className="text-lg font-semibold">Two Tiers</h3>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <div className="rounded-lg border border-border p-4">
                <div className="font-mono text-sm text-primary">Tier 1 — Structural Scan &amp; Analyzers</div>
                <p className="mt-2 text-sm text-text-muted">
                  Deterministic graph queries with no LLM call required for this step. <code>prep_audit</code> (<code>action=&quot;scan&quot;</code>) checks 4 structural categories, and the 11 built-in analyzers run via <code>action=&quot;verify&quot;</code>, pipeline stage <code>audit</code>, or <code>prep opportunities</code>.
                </p>
              </div>
              <div className="rounded-lg border border-border p-4">
                <div className="font-mono text-sm text-primary">Tier 2 — Synthesis</div>
                <p className="mt-2 text-sm text-text-muted">
                  LLM-generated markdown reports produced during pipeline stage <code>audit</code> using your configured large model. Produces 5 summary and architecture documents.
                </p>
              </div>
            </div>
          </div>

          <AnchorHeading id="quick-start" level="h2">Quick Start</AnchorHeading>

          <AnchorHeading id="cli" level="h3">CLI</AnchorHeading>
          <p>
            Audits run via the MCP <code>prep_audit</code> tool, the REST API, or the dashboard&apos;s Audit view — not a standalone CLI scan subcommand. To read or export findings from the latest audit in your terminal, use <code>prep opportunities</code>:
          </p>
          <pre className="rounded-lg bg-surface-raised border border-border p-4"><code>{`# List actionable findings from the latest audit
prep opportunities

# Filter by minimum priority
prep opportunities --priority P1

# Export as SARIF for CI ingestion
prep opportunities --format sarif

# Pipe a high-priority subset to an AI agent prompt
prep opportunities --priority P0 --format ai_prompt`}</code></pre>

          <div className="not-prose my-6">
            <AnimatedCLI script={auditPrSanityCheckDemo} />
          </div>
          <p className="text-xs text-text-muted text-center italic mt-2">
            Preview of an agent session using SourcePrep MCP tools alongside a <code>prep_audit</code> check.
          </p>

          <AnchorHeading id="mcp" level="h3">MCP Tool</AnchorHeading>
          <p>
            <code className="text-primary">prep_audit</code> exposes structural scanning, verification, lint enrichment, and audit report access across Cursor, Devin Desktop (Windsurf), Claude Code, and any MCP-compatible client. Select the operation with <code>action</code>:
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th scope="col" className="py-2 pr-4 text-left font-semibold">Action</th>
                  <th scope="col" className="py-2 text-left font-semibold">What it does</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">scan (default)</td>
                  <td className="py-2 text-xs">Runs structural graph checks across 4 categories (<code>coupling</code>, <code>cycles</code>, <code>hub_concentration</code>, <code>concept_violation</code>), with optional <code>scope</code> and <code>category</code> filters.</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">verify</td>
                  <td className="py-2 text-xs">Runs a named subset of the 11 deterministic <code>analyzers</code> (such as <code>large_files</code> or <code>circular_deps</code>) to confirm whether edits resolved findings.</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">report</td>
                  <td className="py-2 text-xs">Reads a generated report by name (<code>AUDIT_SUMMARY</code>, <code>ARCHITECTURE_ANALYSIS</code>, <code>GAP_ANALYSIS</code>, <code>COMPONENT_INVENTORY</code>, <code>TECH_DEBT_REPORT</code>).</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">refactor</td>
                  <td className="py-2 text-xs">Assembles structural trace context for specified <code>finding_ids</code> (for example <code>[&quot;ARCH-1&quot;, &quot;QUAL-2&quot;]</code>) before modifying code.</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">advise</td>
                  <td className="py-2 text-xs">Returns model and pipeline recommendations tailored to the indexed repository.</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">roadmap</td>
                  <td className="py-2 text-xs">Builds a staged remediation plan from audit findings (supports optional <code>tier</code> filter).</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs">antibodies</td>
                  <td className="py-2 text-xs">Lists constraint checks derived from recorded concept assertions.</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p className="mt-4">
            You can also pass external linter findings via the <code>findings</code> parameter to enrich ruff, eslint, semgrep, or SARIF output with structural context — see the{' '}
            <a href="/guides/audit-enrichment" className="text-primary hover:underline">Audit Enrichment guide</a>.
          </p>

          <AnchorHeading id="api" level="h3">REST API</AnchorHeading>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th scope="col" className="py-2 pr-4 text-left font-semibold">Method</th>
                  <th scope="col" className="py-2 pr-4 text-left font-semibold">Endpoint</th>
                  <th scope="col" className="py-2 text-left font-semibold">Purpose</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">POST</td>
                  <td className="py-2 pr-4 font-mono text-xs">/projects/&#123;id&#125;/pipeline/stages/audit/run</td>
                  <td className="py-2 text-xs">Triggers the <code>audit</code> finalize stage through the orchestrator (runs all 11 deterministic analyzers, then attempts LLM synthesis if configured)</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">GET</td>
                  <td className="py-2 pr-4 font-mono text-xs">/projects/&#123;id&#125;/audit/status</td>
                  <td className="py-2 text-xs">Checks progress and last run metadata</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">GET</td>
                  <td className="py-2 pr-4 font-mono text-xs">/projects/&#123;id&#125;/audit/findings</td>
                  <td className="py-2 text-xs">Returns raw structured findings (filterable)</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">GET</td>
                  <td className="py-2 pr-4 font-mono text-xs">/projects/&#123;id&#125;/audit/reports</td>
                  <td className="py-2 text-xs">Lists generated report documents</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs">GET</td>
                  <td className="py-2 pr-4 font-mono text-xs">/projects/&#123;id&#125;/audit/report/&#123;name&#125;</td>
                  <td className="py-2 text-xs">Reads a specific report</td>
                </tr>
              </tbody>
            </table>
          </div>

          <AnchorHeading id="analyzers" level="h2">Built-in Analyzers</AnchorHeading>
          <p>
            The audit pipeline includes 11 deterministic analyzers. Each queries the trace graph and emits structured findings without calling an LLM:
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th scope="col" className="py-2 pr-4 text-left font-semibold">Analyzer</th>
                  <th scope="col" className="py-2 pr-4 text-left font-semibold">Category</th>
                  <th scope="col" className="py-2 text-left font-semibold">What it checks</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">large_files</td>
                  <td className="py-2 pr-4 text-xs">size</td>
                  <td className="py-2 text-xs">Files over configurable byte thresholds</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">circular_deps</td>
                  <td className="py-2 pr-4 text-xs">architecture</td>
                  <td className="py-2 text-xs">Import cycles (Tarjan&apos;s SCC algorithm)</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">misplaced_imports</td>
                  <td className="py-2 pr-4 text-xs">architecture</td>
                  <td className="py-2 text-xs">Cross-module dependency bottlenecks</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">hub_bottlenecks</td>
                  <td className="py-2 pr-4 text-xs">architecture</td>
                  <td className="py-2 text-xs">Files with disproportionate fan-in (z-score outliers)</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">dead_code</td>
                  <td className="py-2 pr-4 text-xs">quality</td>
                  <td className="py-2 text-xs">Files with zero importers that are not entry points</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">duplicate_logic</td>
                  <td className="py-2 pr-4 text-xs">quality</td>
                  <td className="py-2 text-xs">Files with high summary similarity (Jaccard)</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">tech_debt</td>
                  <td className="py-2 pr-4 text-xs">quality</td>
                  <td className="py-2 text-xs">Aggregated tech debt from file enrichment</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">staleness</td>
                  <td className="py-2 pr-4 text-xs">quality</td>
                  <td className="py-2 text-xs">Enrichments that are out of date</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">test_coverage</td>
                  <td className="py-2 pr-4 text-xs">testing</td>
                  <td className="py-2 text-xs">Source files with no associated test file</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">naming_consistency</td>
                  <td className="py-2 pr-4 text-xs">naming</td>
                  <td className="py-2 text-xs">Language-specific naming convention violations</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs">api_surface</td>
                  <td className="py-2 pr-4 text-xs">coverage</td>
                  <td className="py-2 text-xs">Public symbols missing docstrings</td>
                </tr>
              </tbody>
            </table>
          </div>

          <AnchorHeading id="reports" level="h2">Generated Reports</AnchorHeading>
          <p>
            When pipeline stage <code>audit</code> runs with synthesis enabled (via the dashboard Audit panel, <code>POST /projects/&#123;id&#125;/pipeline/stages/audit/run</code>, or <code>audit_config.auto_synthesize</code>), an LLM generates 5 markdown documents from the findings:
          </p>
          <ul className="list-disc pl-6 space-y-2">
            <li><strong>AUDIT_SUMMARY</strong> — Health grade (A–F), critical findings, top recommendations</li>
            <li><strong>ARCHITECTURE_ANALYSIS</strong> — Module dependency flow, bottlenecks, boundary violations</li>
            <li><strong>GAP_ANALYSIS</strong> — Misplaced concerns, duplicated logic, missing abstractions</li>
            <li><strong>COMPONENT_INVENTORY</strong> — Every file with purpose, module, summary, in-degree</li>
            <li><strong>TECH_DEBT_REPORT</strong> — Debt items by module with remediation roadmap</li>
          </ul>

          <AnchorHeading id="output-location" level="h2">Output Location</AnchorHeading>
          <p>All audit output is stored inside the project&apos;s index directory:</p>
          <pre className="rounded-lg bg-surface-raised border border-border p-4"><code>{`# Standalone mode (default):
~/.local/share/sourceprep/projects/{project-id}/audit/
  ├── findings.json            # Raw structured findings
  ├── audit_manifest.json      # Run metadata (timestamps, counts)
  ├── AUDIT_SUMMARY.md         # LLM-generated (if synthesized)
  ├── ARCHITECTURE_ANALYSIS.md
  ├── GAP_ANALYSIS.md
  ├── COMPONENT_INVENTORY.md
  └── TECH_DEBT_REPORT.md

# Embedded mode:
/path/to/project/.sourceprep/audit/
  └── (same files)`}</code></pre>
          <p>
            These files are served via the audit REST API (<code>GET /projects/&#123;id&#125;/audit/reports</code>,{' '}
            <code>GET /projects/&#123;id&#125;/audit/report/&#123;name&#125;</code>) and through the MCP{' '}
            <code>prep_audit</code> tool with <code>action=&quot;report&quot;</code>, so your AI tools can retrieve them by name. (In embedded mode the <code>.sourceprep/audit/</code> directory is excluded from the walker, so reports are not surfaced via <code>prep_search</code>.)
          </p>

          <AnchorHeading id="settings" level="h2">Settings</AnchorHeading>
          <p>
            Audit behavior is configured in the <code>audit_config</code> block of <code>ui_config.json</code> (read at audit-run time):
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th scope="col" className="py-2 pr-4 text-left font-semibold">Setting</th>
                  <th scope="col" className="py-2 pr-4 text-left font-semibold">Default</th>
                  <th scope="col" className="py-2 text-left font-semibold">Description</th>
                </tr>
              </thead>
              <tbody className="text-text-muted">
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">auto_run_after_deep</td>
                  <td className="py-2 pr-4 text-xs">false</td>
                  <td className="py-2 text-xs">Run the 11 Tier 1 analyzers automatically after deep enrichment completes when <code>config.auto_rebuild.enabled</code> is true</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">auto_synthesize</td>
                  <td className="py-2 pr-4 text-xs">false</td>
                  <td className="py-2 text-xs">Also generate the 5 LLM markdown reports during automated audit runs</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">large_file_threshold_bytes</td>
                  <td className="py-2 pr-4 text-xs">80,000</td>
                  <td className="py-2 text-xs">File size for &quot;critical&quot; severity (~2000 lines)</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">large_file_warning_bytes</td>
                  <td className="py-2 pr-4 text-xs">40,000</td>
                  <td className="py-2 text-xs">File size for &quot;warning&quot; severity (~1000 lines)</td>
                </tr>
                <tr className="border-b border-border/50">
                  <td className="py-2 pr-4 font-mono text-xs">hub_z_threshold</td>
                  <td className="py-2 pr-4 text-xs">2.0</td>
                  <td className="py-2 text-xs">Z-score for hub bottleneck detection</td>
                </tr>
                <tr>
                  <td className="py-2 pr-4 font-mono text-xs">similarity_threshold</td>
                  <td className="py-2 pr-4 text-xs">0.65</td>
                  <td className="py-2 text-xs">Jaccard threshold for duplicate logic detection</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div className="not-prose">
            <DemoOpportunitiesWithItems />
            <p className="text-xs text-text-subtle italic -mt-4">
              Live preview: Opportunities panel consolidating audit findings with severity and category filters.
            </p>
          </div>

          <AnchorHeading id="pipeline-connection" level="h2">Pipeline Connection</AnchorHeading>
          <p>
            Codebase Audit connects to the enrichment pipeline in four steps:
          </p>
          <ol className="list-decimal pl-6 space-y-2">
            <li>The enrichment pipeline runs to completion and writes the trace graph, enrichment data, module clusters, and <code>atlas.json</code>.</li>
            <li>You trigger an audit on demand (via <code>prep_audit</code>, the REST stage-run endpoint, or the dashboard Audit view) to compute findings and optional reports.</li>
            <li>When project auto-run is enabled (<code>config.auto_rebuild.enabled</code>) and <code>audit_config.auto_run_after_deep</code> is true, Tier 1 analyzers run automatically after deep enrichment completes (adding Tier 2 synthesis when <code>audit_config.auto_synthesize</code> is also true).</li>
            <li>Reports and findings are served over the REST API (<code>GET /projects/&#123;id&#125;/audit/reports</code>, <code>GET /projects/&#123;id&#125;/audit/report/&#123;name&#125;</code>) and via <code>prep_audit</code> (<code>action=&quot;report&quot;</code>).</li>
          </ol>
        </div>
      </div>
    </div>
  );
}
