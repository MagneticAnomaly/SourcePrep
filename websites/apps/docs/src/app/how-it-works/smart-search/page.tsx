import { AnchorHeading } from '../../../components/AnchorHeading';
import { ConceptPageShell } from '../../../components/ConceptPageShell';

export const metadata = {
  title: 'Smart Search',
  description:
    'How prep_search routes your query to the right backend — symbol lookup, semantic search, concepts, or trace graph — based on what you actually asked.',
};

const SECTIONS = [
  { id: 'overview',         label: 'Why Routing Matters' },
  { id: 'intents',          label: 'The Seven Intents' },
  { id: 'override',         label: 'Overriding the Classifier' },
  { id: 'query-rewriting',  label: 'Query Rewriting' },
  { id: 'evaluation-order', label: 'How Ties Are Broken' },
];

export default function Page() {
  return (
    <ConceptPageShell
      subtitle="How It Works"
      title="Smart Search"
      description={`"Where is the login handler?" and "Why does the login handler bypass the rate limiter?" are different questions that deserve different answers. SourcePrep reads the shape of your query and routes it to the right backend automatically.`}
      sections={SECTIONS}
    >
        <div className="prose max-w-none">
          <AnchorHeading id="overview" level="h2">Why routing matters</AnchorHeading>
          <p>
            A single search tool is only good at one kind of answer. If
            everything goes through semantic search, exact symbol lookups get
            polluted with near-matches. If everything goes through the symbol
            index, conceptual questions return nothing. SourcePrep classifies
            your query into one of seven intents and sends it to the backend
            that actually knows how to answer it.
          </p>
          <p>
            Classification runs locally via deterministic regex rules before retrieval, avoiding any
            model inference so identical queries always route to the same backend.
          </p>

          <AnchorHeading id="intents" level="h2">The seven intents</AnchorHeading>

          <div className="my-8 space-y-4 pl-4 border-l-4 border-primary">
            <div>
              <span className="font-semibold text-text">LOCATE</span>
              <p className="text-sm text-text-muted">
                Triggers on <em>where is</em>, <em>find</em>, <em>show me</em>.
                Routes to symbol lookup. Returns path, signature, and line
                number — the kind of answer you&apos;d get from &quot;Go to
                Definition.&quot;
              </p>
              <p className="text-xs text-text-muted mt-1 font-mono">e.g. &quot;where is the login handler&quot;</p>
              <pre className="mt-3 bg-surface border border-border rounded-lg p-3 text-xs font-mono overflow-x-auto text-text-muted">
{`prep_search(query="where is the login handler")
# intent: locate (high) -> rewritten: "login handler" -> symbol lookup`}
              </pre>
            </div>

            <div>
              <span className="font-semibold text-text">EXPLAIN</span>
              <p className="text-sm text-text-muted">
                Triggers on <em>how does</em>, <em>what does</em>, or anything
                without a stronger signal. Runs semantic search with trace
                expansion so you see both the code and its immediate
                collaborators. This is the default.
              </p>
              <p className="text-xs text-text-muted mt-1 font-mono">e.g. &quot;how does authentication work&quot;</p>
            </div>

            <div>
              <span className="font-semibold text-text">RATIONALE</span>
              <p className="text-sm text-text-muted">
                Triggers on <em>why</em>. Hits recorded concepts first — the
                place where business rules and design decisions live — and
                falls back to semantic search if nothing lands.
              </p>
              <p className="text-xs text-text-muted mt-1 font-mono">e.g. &quot;why does the billing queue retry twice&quot;</p>
              <pre className="mt-3 bg-surface border border-border rounded-lg p-3 text-xs font-mono overflow-x-auto text-text-muted">
{`prep_search(query="why does the billing queue retry twice")
# intent: rationale (high) -> checks recorded concepts before semantic fallback`}
              </pre>
            </div>

            <div>
              <span className="font-semibold text-text">TRACE</span>
              <p className="text-sm text-text-muted">
                Triggers on <em>who calls</em>, <em>who imports</em>,{' '}
                <em>dependents of</em>. Routes through <code>prep_impact</code>{' '}
                so you get graph-accurate callers and importers rather than
                string matches.
              </p>
              <p className="text-xs text-text-muted mt-1 font-mono">e.g. &quot;who imports the rate limiter&quot;</p>
            </div>

            <div>
              <span className="font-semibold text-text">EXAMPLE</span>
              <p className="text-sm text-text-muted">
                Triggers on <em>example of</em>, <em>how to use</em>. Returns
                real call sites rather than the definition — the thing you
                actually want when you&apos;re trying to use an API.
              </p>
              <p className="text-xs text-text-muted mt-1 font-mono">e.g. &quot;example of using the retry decorator&quot;</p>
            </div>

            <div>
              <span className="font-semibold text-text">COMPARE</span>
              <p className="text-sm text-text-muted">
                Triggers on <em>difference between</em>, <em>X vs Y</em>.
                Pulls both sides in parallel so they can be read side-by-side.
              </p>
              <p className="text-xs text-text-muted mt-1 font-mono">e.g. &quot;difference between eager and lazy loader&quot;</p>
            </div>

            <div>
              <span className="font-semibold text-text">DISCOVER</span>
              <p className="text-sm text-text-muted">
                Triggers on <em>what&apos;s in</em>, <em>overview of</em>.
                Returns a module-level summary — the right altitude for
                orientation rather than a specific answer.
              </p>
              <p className="text-xs text-text-muted mt-1 font-mono">e.g. &quot;what&apos;s in the auth directory&quot;</p>
            </div>
          </div>

          <AnchorHeading id="override" level="h2">Overriding the classifier</AnchorHeading>
          <p>
            The classifier is right most of the time, but it&apos;s not
            magic. If you know what you want and the phrasing is ambiguous,
            pass <code>intent</code> explicitly:
          </p>
          <pre className="bg-surface border border-border rounded-xl p-5 text-sm font-mono overflow-x-auto">
{`prep_search(query="session token", intent="locate")`}
          </pre>
          <p className="mt-4">
            Every returned result includes the intent that was used, so you
            can see at a glance whether routing matched your mental model.
          </p>

          <AnchorHeading id="query-rewriting" level="h2">Query rewriting</AnchorHeading>
          <p>
            Once an intent is detected, SourcePrep strips the signal words
            (&quot;where is&quot;, &quot;why does&quot;, &quot;how to&quot;)
            before passing the remainder to the chosen backend. That means{' '}
            <em>&quot;where is the login handler&quot;</em> becomes a clean{' '}
            <code>login handler</code> lookup against the symbol index —
            without the scaffolding words polluting the score.
          </p>

          <AnchorHeading id="evaluation-order" level="h2">How ties are broken</AnchorHeading>
          <p>
            A query can match multiple intent patterns at once. The classifier
            picks the most specific one using this priority:
          </p>
          <ol className="list-decimal pl-5 mt-2 space-y-1">
            <li>TRACE</li>
            <li>RATIONALE</li>
            <li>COMPARE</li>
            <li>EXAMPLE</li>
            <li>DISCOVER</li>
            <li>LOCATE</li>
            <li>EXPLAIN (fallback — always wins if nothing else matched)</li>
          </ol>
          <p className="mt-4">
            So &quot;why does the login handler retry&quot; routes to
            RATIONALE (concepts) rather than LOCATE (symbol lookup), because
            the <em>why</em> signal wins over the <em>login handler</em> noun
            phrase.
          </p>

          <div className="mt-8 rounded-xl border border-border bg-surface p-6">
            <p className="font-semibold text-text">Good to know</p>
            <ul className="mt-2 list-disc pl-5 space-y-2 text-text-muted">
              <li>Classification runs locally via deterministic pattern matching — zero model inference, zero network calls, and zero external telemetry.</li>
              <li>Results include a confidence score alongside the chosen intent, so low-confidence routes can be audited.</li>
              <li>If none of the patterns hit, the query defaults to EXPLAIN and runs as plain semantic search.</li>
            </ul>
          </div>
        </div>
    </ConceptPageShell>
  );
}
