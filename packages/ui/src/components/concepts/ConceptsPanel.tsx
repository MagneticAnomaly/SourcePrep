import { useState } from 'react';
import {
  Brain,
  Sparkles,
  MessageCircleQuestion,
  Tag,
  AlertTriangle,
  CheckCircle2,
  Loader2,
  ChevronRight,
  Trash2,
  Send,
  RefreshCw,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { StageRegenerateButton } from '../pipeline/StageRegenerateButton';
import { Button } from '../primitives/Button';

// ── Types ────────────────────────────────────────────────────────

export interface ConceptItem {
  id: string;
  title: string;
  content: string;
  category: string;
  status: 'seed' | 'active' | 'archived';
  confidence?: number;
  anchors?: string[];
  tags?: string[];
  stale?: boolean;
  stale_reason?: string;
  created_at?: number;
}

export interface ConceptQuestionItem {
  id: string;
  question: string;
  context: string;
  suggested_category: string;
  target_module?: string;
  answered: boolean;
}

export interface ConceptStats {
  total: number;
  active: number;
  seeds: number;
  archived: number;
  stale: number;
  pending_questions: number;
  by_category: Record<string, number>;
  coverage_pct?: number;
  total_modules?: number;
  covered_modules?: number;
  // Phase 125b: per-kind counts. The two-layer architecture distinguishes
  // the curated cross-cutting layer (concept) from the per-module
  // foundation layer (module_rationale). When present, render both.
  concepts_count?: number;
  module_rationale_count?: number;
}

export interface ConceptsPanelProps {
  concepts: ConceptItem[];
  questions: ConceptQuestionItem[];
  stats: ConceptStats | null;
  loading: boolean;
  initializing: boolean;
  error: string | null;
  /** Initialize OR regenerate — both paths now run through the
   *  orchestrator-backed seed_concepts worker. The panel
   *  uses this callback for both the empty-state "Initialize Concepts"
   *  button AND the populated-state "Regenerate" button. */
  onInitialize: () => void;
  onApprove: (id: string) => void;
  onArchive: (id: string) => void;
  onDelete: (id: string) => void;
  onMarkFresh?: (id: string) => void;
  onAnswerQuestion: (questionId: string, answer: string) => void;
  onRefresh?: () => void;
  onOpenDetail?: () => void;
}

// ── Category Styles (WCAG 2.2 AA in Light & Dark) ────────────────

const CATEGORY_CLASSES: Record<string, string> = {
  architecture: 'bg-sky-500/10 text-sky-800 dark:text-sky-300 border-sky-600/25 dark:border-sky-400/30',
  domain:       'bg-emerald-500/10 text-emerald-800 dark:text-emerald-300 border-emerald-600/25 dark:border-emerald-400/30',
  product:      'bg-green-500/10 text-green-800 dark:text-green-300 border-green-600/25 dark:border-green-400/30',
  epistemic:    'bg-purple-500/10 text-purple-800 dark:text-purple-300 border-purple-600/25 dark:border-purple-400/30',
  process:      'bg-amber-500/10 text-amber-800 dark:text-amber-300 border-amber-600/25 dark:border-amber-400/30',
  brand:        'bg-pink-500/10 text-pink-800 dark:text-pink-300 border-pink-600/25 dark:border-pink-400/30',
  security:     'bg-rose-500/10 text-rose-800 dark:text-rose-300 border-rose-600/25 dark:border-rose-400/30',
  technical:    'bg-blue-500/10 text-blue-800 dark:text-blue-300 border-blue-600/25 dark:border-blue-400/30',
  pattern:      'bg-violet-500/10 text-violet-800 dark:text-violet-300 border-violet-600/25 dark:border-violet-400/30',
  constraint:   'bg-red-500/10 text-red-800 dark:text-red-300 border-red-600/25 dark:border-red-400/30',
  decision:     'bg-orange-500/10 text-orange-800 dark:text-orange-300 border-orange-600/25 dark:border-orange-400/30',
};

function CategoryBadge({ category }: { category: string }) {
  const colorClass = CATEGORY_CLASSES[category] || CATEGORY_CLASSES.technical;
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-xs font-medium capitalize',
        colorClass,
      )}
    >
      <Tag className="h-3 w-3 shrink-0" />
      {category}
    </span>
  );
}

function StatusBadge({ status }: { status: string }) {
  if (status === 'seed') {
    return (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-800 dark:text-amber-300">
        <Sparkles className="h-3 w-3 shrink-0" />
        seed
      </span>
    );
  }
  if (status === 'active') {
    return (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700 dark:text-emerald-300">
        <CheckCircle2 className="h-3 w-3 shrink-0" />
        active
      </span>
    );
  }
  return null;
}

// ── Empty State ──────────────────────────────────────────────────

function EmptyState({ onInitialize, initializing }: { onInitialize: () => void; initializing: boolean }) {
  return (
    <div className="flex flex-col items-center justify-center gap-4 px-4 py-8 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-primary/25 bg-primary/10 text-primary">
        <Brain className="h-6 w-6" />
      </div>
      <div className="space-y-1.5">
        <h3 className="text-sm font-semibold text-text">
          No Concepts Yet
        </h3>
        <p className="max-w-xs text-xs leading-relaxed text-text-muted">
          Concepts capture the <em>why</em> behind your code — business rationale, design decisions, domain knowledge.
          Initialize to seed from your pipeline data.
        </p>
      </div>
      <Button
        variant="default"
        size="sm"
        onClick={onInitialize}
        disabled={initializing}
        className="gap-1.5"
      >
        {initializing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
        {initializing ? 'Generating...' : 'Initialize Concepts'}
      </Button>
    </div>
  );
}

// ── Stats Bar ────────────────────────────────────────────────────

function StatsBar({ stats, onRefresh, loading, onRegenerate, regenerating }: {
  stats: ConceptStats;
  onRefresh?: () => void;
  loading?: boolean;
  onRegenerate?: () => void;
  regenerating?: boolean;
}) {
  // Phase 125b: when per-kind counts are present, lead with the two
  // layers (concept = curated cross-cutting, rationale = per-module
  // foundation). Falls back to legacy active/seeds/stale for older
  // backends that don't yet emit per-kind counts.
  const hasKindBreakdown =
    typeof stats.concepts_count === 'number' &&
    typeof stats.module_rationale_count === 'number';
  const items = hasKindBreakdown
    ? [
        { label: 'Concepts',  value: stats.concepts_count!,         dotClass: 'bg-sky-500' },
        { label: 'Rationale', value: stats.module_rationale_count!, dotClass: 'bg-violet-500' },
        { label: 'Active',    value: stats.active,                  dotClass: 'bg-emerald-500' },
        { label: 'Seeds',     value: stats.seeds,                   dotClass: 'bg-amber-500' },
      ]
    : [
        { label: 'Active', value: stats.active, dotClass: 'bg-emerald-500' },
        { label: 'Seeds',  value: stats.seeds,  dotClass: 'bg-amber-500' },
        { label: 'Stale',  value: stats.stale,  dotClass: 'bg-red-500' },
      ];
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-b border-border-subtle bg-surface px-3 py-2">
      {items.map((item) => (
        <div key={item.label} className="flex items-center gap-1.5 text-xs">
          <span className={cn('h-2 w-2 rounded-full shrink-0', item.dotClass)} />
          <span className="text-text-muted">{item.label}</span>
          <span className="font-semibold tabular-nums text-text">{item.value}</span>
        </div>
      ))}
      <div className="ml-auto flex items-center gap-2">
        {stats.pending_questions > 0 && (
          <div className="flex items-center gap-1 text-xs font-medium text-primary">
            <MessageCircleQuestion className="h-3.5 w-3.5 shrink-0" />
            <span className="tabular-nums">
              {stats.pending_questions} question{stats.pending_questions !== 1 ? 's' : ''}
            </span>
          </div>
        )}
        {onRefresh && (
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            title="Refresh concepts"
            aria-label="Refresh concepts"
            className="flex h-6 w-6 items-center justify-center rounded text-text-muted transition-colors hover:bg-surface-raised hover:text-text disabled:cursor-default disabled:opacity-40"
          >
            <RefreshCw className={cn('h-3.5 w-3.5', loading && 'animate-spin')} />
          </button>
        )}
        {onRegenerate && (
          <StageRegenerateButton
            onRegenerate={onRegenerate}
            regenerating={regenerating}
          />
        )}
      </div>
    </div>
  );
}

// ── Concept Row ──────────────────────────────────────────────────

function ConceptRow({ concept, onApprove, onArchive, onDelete, onMarkFresh }: {
  concept: ConceptItem;
  onApprove: (id: string) => void;
  onArchive: (id: string) => void;
  onDelete: (id: string) => void;
  onMarkFresh?: (id: string) => void;
}) {
  return (
    <div className="flex flex-col gap-1.5 border-b border-border-subtle px-3 py-2.5 transition-colors hover:bg-surface-raised/50">
      <div className="flex flex-wrap items-center gap-2">
        <span className="min-w-0 flex-1 text-sm font-semibold text-text">
          {concept.title}
        </span>
        <CategoryBadge category={concept.category} />
        <StatusBadge status={concept.status} />
        {concept.stale && (
          <span className="inline-flex items-center gap-1 text-xs font-medium text-red-700 dark:text-red-300">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
            stale
            {onMarkFresh && (
              <button
                type="button"
                onClick={(e) => { e.stopPropagation(); onMarkFresh(concept.id); }}
                className="ml-1 rounded border border-red-600/30 bg-red-500/10 px-1.5 py-0.5 text-xs font-medium text-red-700 transition-colors hover:bg-red-500/20 dark:border-red-400/30 dark:text-red-300"
                title={concept.stale_reason || 'Mark as reviewed'}
              >
                dismiss
              </button>
            )}
          </span>
        )}
      </div>
      <p className="line-clamp-2 text-xs leading-relaxed text-text-muted">
        {concept.content}
      </p>
      {concept.anchors && concept.anchors.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {concept.anchors.slice(0, 3).map((a) => (
            <span
              key={a}
              className="rounded border border-border-subtle bg-surface-raised px-1.5 py-0.5 font-mono text-xs text-text-muted"
            >
              {a.split('/').pop()}
            </span>
          ))}
        </div>
      )}
      <div className="mt-0.5 flex items-center gap-1.5">
        {concept.status === 'seed' && (
          <>
            <Button variant="pill" tone="success" onClick={() => onApprove(concept.id)}>
              Approve
            </Button>
            <Button variant="pill" tone="default" onClick={() => onArchive(concept.id)}>
              Dismiss
            </Button>
          </>
        )}
        {concept.status === 'active' && (
          <Button variant="pill" tone="default" onClick={() => onArchive(concept.id)}>
            Archive
          </Button>
        )}
        <Button
          variant="ghost"
          size="icon-sm"
          className="ml-auto text-text-muted hover:text-error"
          onClick={() => onDelete(concept.id)}
          title="Delete concept"
          aria-label={`Delete concept ${concept.title}`}
        >
          <Trash2 className="h-3.5 w-3.5" />
        </Button>
      </div>
    </div>
  );
}

// ── Question Row ────────────────────────────────────────────────

function QuestionRow({ question, onAnswer }: {
  question: ConceptQuestionItem;
  onAnswer: (questionId: string, answer: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [answerText, setAnswerText] = useState('');

  const submitAnswer = () => {
    if (!answerText.trim()) return;
    onAnswer(question.id, answerText.trim());
    setAnswerText('');
    setExpanded(false);
  };

  return (
    <div className="flex flex-col gap-2 border-b border-border-subtle px-3 py-2.5">
      <button
        type="button"
        aria-expanded={expanded}
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-start gap-2 text-left transition-colors hover:text-primary"
      >
        <MessageCircleQuestion className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
        <div className="min-w-0 flex-1">
          <span className="text-sm font-medium text-text">
            {question.question}
          </span>
          {question.context && (
            <p className="mt-0.5 text-xs leading-relaxed text-text-muted">
              {question.context}
            </p>
          )}
        </div>
        <CategoryBadge category={question.suggested_category} />
      </button>
      {expanded && (
        <div className="flex gap-2 pl-6">
          <input
            type="text"
            value={answerText}
            onChange={(e) => setAnswerText(e.target.value)}
            placeholder="Type your answer..."
            aria-label={`Answer for: ${question.question}`}
            onKeyDown={(e) => {
              if (e.key === 'Enter') submitAnswer();
            }}
            className="flex-1 rounded-md border border-border bg-surface-raised px-2.5 py-1.5 text-xs text-text placeholder:text-text-subtle focus:outline-none focus:ring-2 focus:ring-primary"
          />
          <button
            type="button"
            onClick={submitAnswer}
            disabled={!answerText.trim()}
            aria-label="Submit answer"
            className={cn(
              'inline-flex items-center justify-center rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors',
              answerText.trim()
                ? 'bg-primary text-primary-foreground hover:bg-primary-hover'
                : 'cursor-not-allowed bg-surface-raised text-text-subtle',
            )}
          >
            <Send className="h-3.5 w-3.5" />
          </button>
        </div>
      )}
    </div>
  );
}

// ── Coverage Bar ────────────────────────────────────────────

function CoverageBar({ stats }: { stats: ConceptStats }) {
  const pct = stats.coverage_pct ?? 0;
  const total = stats.total_modules ?? 0;
  const covered = stats.covered_modules ?? 0;
  if (total === 0) return null;

  const barTone =
    pct >= 80
      ? 'bg-emerald-600 dark:bg-emerald-400'
      : pct >= 50
        ? 'bg-amber-600 dark:bg-amber-400'
        : 'bg-red-600 dark:bg-red-400';

  return (
    <div className="border-t border-border-subtle bg-surface px-3 py-2">
      <div className="mb-1 flex items-center justify-between text-xs">
        <span className="text-text-muted">Module coverage</span>
        <span className="font-semibold tabular-nums text-text">
          {covered}/{total} ({pct}%)
        </span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-surface-raised">
        <div
          className={cn('h-full rounded-full transition-[width] duration-300 ease-out', barTone)}
          style={{ width: `${Math.min(pct, 100)}%` }}
        />
      </div>
    </div>
  );
}

// ── Main Panel ───────────────────────────────────────────────────

export function ConceptsPanel({
  concepts,
  questions,
  stats,
  loading,
  initializing,
  error,
  onInitialize,
  onApprove,
  onArchive,
  onDelete,
  onAnswerQuestion,
  onMarkFresh,
  onRefresh,
  onOpenDetail,
}: ConceptsPanelProps) {
  const isEmpty = !loading && concepts.length === 0 && questions.length === 0;

  return (
    <div className="flex h-full flex-col overflow-hidden bg-surface text-text">
      {error && (
        <div className="border-b border-red-600/25 bg-red-500/10 px-3 py-2 text-xs text-red-700 dark:border-red-400/30 dark:text-red-300">
          {error}
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center gap-2 p-10 text-sm text-text-muted">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading concepts...
        </div>
      ) : isEmpty ? (
        <EmptyState onInitialize={onInitialize} initializing={initializing} />
      ) : (
        <>
          {stats && (
            <StatsBar
              stats={stats}
              onRefresh={onRefresh}
              loading={loading}
              onRegenerate={onInitialize}
              regenerating={initializing}
            />
          )}

          <div className="flex-1 overflow-y-auto">
            {concepts.slice(0, 20).map((c) => (
              <ConceptRow
                key={c.id}
                concept={c}
                onApprove={onApprove}
                onArchive={onArchive}
                onDelete={onDelete}
                onMarkFresh={onMarkFresh}
              />
            ))}

            {questions.length > 0 && (
              <div className="mt-1 border-t border-border">
                <div className="flex items-center gap-1.5 px-3 pb-1 pt-2.5 text-xs font-semibold uppercase tracking-wide text-primary">
                  <MessageCircleQuestion className="h-3.5 w-3.5 shrink-0" />
                  Questions ({questions.length})
                </div>
                {questions.slice(0, 5).map((q) => (
                  <QuestionRow key={q.id} question={q} onAnswer={onAnswerQuestion} />
                ))}
              </div>
            )}
          </div>

          {stats && <CoverageBar stats={stats} />}

          {onOpenDetail && (
            <button
              type="button"
              onClick={onOpenDetail}
              className="flex items-center justify-center gap-1 border-t border-border-subtle bg-surface px-3 py-2 text-xs font-medium text-primary transition-colors hover:bg-surface-raised"
            >
              {concepts.length > 20 ? `View all ${concepts.length} concepts` : 'Open detail view'}
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          )}
        </>
      )}
    </div>
  );
}
