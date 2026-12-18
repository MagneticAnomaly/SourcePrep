import Link from 'next/link';
import { AnchorHeading } from '../../../components/AnchorHeading';

export const metadata = {
  title: 'Audit Enrichment',
  description:
    'Pipe lint and static-analysis findings through prep_audit to get structural context — dependent count, hub status, related concepts, observations, and risk score — attached to each result.',
};

export default function Page() {
  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-3xl px-6 pb-16 pt-0">
        <Link href="/" className="text-sm text-text-muted">
          ← Back to Docs
        </Link>

        <h1 className="mt-6 text-3xl font-bold tracking-tight">
          Audit Enrichment
        </h1>
        <p className="mt-4 text-lg text-text-muted">
          A lint warning in a hub file that 200 other files depend on is not the
          same as the same warning in a one-off script. SourcePrep takes raw
          findings from your linter and annotates each one with structural
          context so you can triage by blast radius, not just by severity.
        </p>

        <div className="mt-12 prose max-w-none">
          <AnchorHeading id="overview" level="h2">What it does</AnchorHeading>
          <p>
            Feed <code>prep_audit</code> a list of findings from any tool —
            ruff, ESLint, semgrep, CodeQL, GitHub Code Scanning — and SourcePrep
            layers structural information on top of each one:
          </p>
          <ul className="list-disc pl-5 mt-2 space-y-2">
            <li><span className="font-semibold text-text">Dependent count</span> — how many other files import the flagged file.</li>
            <li><span className="font-semibold text-text">Hub status</span> — <code>critical</code>, <code>high</code>, <code>moderate</code>, or <code>low</code>, derived from the file&apos;s position in the graph.</li>
            <li><span className="font-semibold text-text">Module</span> — which architectural module the file belongs to.</li>
            <li><span className="font-semibold text-text">Related concepts</span> — business rules or design decisions recorded for that file.</li>
            <li><span className="font-semibold text-text">Observations</span> — cross-session notes saved against that file via <code>prep_observe</code>.</li>
            <li><span className="font-semibold text-text">Risk score</span> — a 0.0–1.0 number computed from hub status, related constraint or architecture concepts, and observations. The finding&apos;s severity is not an input.</li>
            <li><span className="font-semibold text-text">Recommendation</span> — a short plain-language hint about where this finding sits on the triage spectrum.</li>
          </ul>

          <AnchorHeading id="simple-format" level="h2">Simple format</AnchorHeading>
          <p>
            The simplest way to use this is with a flat list of findings. Each
            finding needs a file path and a message. The line, the severity, and the
            tool that produced it are optional.
          </p>
          <pre className="bg-surface border border-border rounded-xl p-5 text-sm font-mono overflow-x-auto">
{`prep_audit(findings=[
  {
    "file": "src/prep/core/indexer.py",
    "line": 142,
    "message": "Unused import: pathlib.PurePath",
    "severity": "warning",
    "tool": "ruff"
  }
])`}
          </pre>
          <p className="mt-4">
            SourcePrep returns each finding with a <code>prep</code> object
            attached:
          </p>
          <pre className="bg-surface border border-border rounded-xl p-5 text-sm font-mono overflow-x-auto">
{`{
  "file": "src/prep/core/indexer.py",
  "line": 142,
  "message": "Unused import: pathlib.PurePath",
  "severity": "warning",
  "tool": "ruff",
  "prep": {
    "dependents": 47,
    "hub_status": "critical",
    "module": "core",
    "concepts": ["indexer-must-be-idempotent"],
    "observations": ["2026-11-04: Walkers skip symlinks unless follow_symlinks is enabled."],
    "risk_score": 0.44,
    "recommendation": "Critical hub file — changes here ripple to 47 dependents. Existing concept: indexer-must-be-idempotent Flagged 1 times in observations. Prioritize — high structural impact with planned work already documented."
  }
}`}
          </pre>

          <AnchorHeading id="sarif" level="h2">SARIF round-trip</AnchorHeading>
          <p>
            If your pipeline already speaks SARIF (GitHub Code Scanning,
            semgrep, CodeQL), hand the SARIF document directly to{' '}
            <code>prep_audit</code>. SourcePrep detects the format, enriches each
            result that has a file location, and returns a valid SARIF document back — the structural
            context rides along as <code>properties.prep</code> on each result.
          </p>
          <pre className="bg-surface border border-border rounded-xl p-5 text-sm font-mono overflow-x-auto">
{`# Your tool emits SARIF
semgrep --config auto --sarif --output findings.sarif

# Pipe it through prep_audit
prep_audit(findings=<SARIF dict>)

# Back comes enriched SARIF — each result with a file location now has properties.prep`}
          </pre>
          <p className="mt-4">
            Both SARIF 2.0.0 and 2.1.0 are accepted. The returned document
            round-trips cleanly into any SARIF viewer — the enrichment is
            additive, not destructive.
          </p>

          <AnchorHeading id="why" level="h2">Why this matters</AnchorHeading>
          <p>
            Linters and scanners are structure-blind by design — they look at
            one file at a time. That produces long flat lists where a dead
            import in a leaf utility looks identical to a dead import in a file
            that forty modules depend on. SourcePrep fixes that triage gap
            without changing your scanner:
          </p>
          <ul className="list-disc pl-5 mt-2 space-y-2">
            <li>Sort by <code>risk_score</code> to get the blast-radius-aware queue.</li>
            <li>Filter by <code>hub_status</code> to isolate findings in fragile areas.</li>
            <li>Cross-reference <code>concepts</code> to see which findings touch codified business rules.</li>
          </ul>

          <AnchorHeading id="example-workflow" level="h2">Example workflow</AnchorHeading>
          <p>
            Run audit enrichment in four steps inside an AI agent or CI job:
          </p>
          <ol className="list-decimal pl-5 mt-2 space-y-2">
            <li>Run your linter and export JSON or SARIF.</li>
            <li>Call <code>prep_audit(findings=...)</code>.</li>
            <li>Sort enriched results by <code>risk_score</code> descending.</li>
            <li>Address top-ranked findings first, where a fix protects high-fan-in modules.</li>
          </ol>

          <div className="mt-8 rounded-xl border border-border bg-surface p-6">
            <p className="font-semibold text-text">Good to know</p>
            <ul className="mt-2 list-disc pl-5 space-y-2 text-text-muted">
              <li>Enrichment is read-only and runs locally against your existing index — nothing is sent to external servers.</li>
              <li>A finding whose file is not in the trace graph is still returned with a <code>prep</code> object (0 dependents, <code>low</code> hub status). A finding with no file path comes back without a <code>prep</code> object and is counted as <code>unenriched</code> in the summary.</li>
              <li>The <code>tool</code> field is preserved end-to-end so downstream dashboards can still group by linter.</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
