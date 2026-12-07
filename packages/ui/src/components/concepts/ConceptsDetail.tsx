import { useState, useMemo } from 'react';
import {
  Brain,
  Sparkles,
  MessageCircleQuestion,
  Tag,
  AlertTriangle,
  CheckCircle2,
  Trash2,
  Send,
  Filter,
  Search,
  RefreshCw,
  ArrowLeft,
  X,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';
import type { ConceptItem, ConceptQuestionItem, ConceptStats } from './ConceptsPanel';

// ── Types ────────────────────────────────────────────────────────

export interface ConceptsDetailProps {
  concepts: ConceptItem[];
  questions: ConceptQuestionItem[];
  stats: ConceptStats | null;
  loading: boolean;
  onApprove: (id: string) => void;
  onArchive: (id: string) => void;
  onDelete: (id: string) => void;
  onMarkFresh?: (id: string) => void;
  onAnswerQuestion: (questionId: string, answer: string) => void;
  onRefresh?: () => void;
  onBack?: () => void;
  onClose?: () => void;
}

// ── Category Styles (WCAG 2.2 AA in Light & Dark) ───────────────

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

// ── Subcomponents ───────────────────────────────────────────────

function CategoryBadge({ category, onClick, active }: { category: string; onClick?: () => void; active?: boolean }) {
  const colorClass = CATEGORY_CLASSES[category] || CATEGORY_CLASSES.technical;
  const content = (
    <>
      <Tag className="h-3 w-3 shrink-0" />
      {category}
    </>
  );

  if (onClick) {
    return (
      <button
        type="button"
        aria-pressed={active}
        onClick={onClick}
        className={cn(
          'inline-flex items-center gap-1 rounded border px-2 py-1 text-xs font-medium capitalize transition-colors',
          active
            ? 'border-primary bg-primary text-primary-foreground'
            : cn(colorClass, 'hover:bg-surface-raised'),
        )}
      >
        {content}
      </button>
    );
  }

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded border px-2 py-0.5 text-xs font-medium capitalize',
        colorClass,
      )}
    >
      {content}
    </span>
  );
}

function StatusFilter({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const options = [
    { key: 'all', label: 'All' },
    { key: 'active', label: 'Active', dotClass: 'bg-emerald-500' },
    { key: 'seed', label: 'Seeds', dotClass: 'bg-amber-500' },
  ];
  return (
    <div className="flex items-center gap-1" role="group" aria-label="Filter by status">
      {options.map((opt) => {
        const isActive = value === opt.key;
        return (
          <button
            key={opt.key}
            type="button"
            aria-pressed={isActive}
            onClick={() => onChange(opt.key)}
            className={cn(
              'inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors',
              isActive
                ? 'border-primary/50 bg-primary/10 text-primary'
                : 'border-border bg-surface text-text-muted hover:bg-surface-raised hover:text-text',
            )}
          >
            {opt.dotClass && <span className={cn('h-2 w-2 rounded-full shrink-0', opt.dotClass)} />}
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}

function DetailConceptCard({
  concept, onApprove, onArchive, onDelete, onMarkFresh,
}: {
  concept: ConceptItem;
  onApprove: (id: string) => void;
  onArchive: (id: string) => void;
  onDelete: (id: string) => void;
  onMarkFresh?: (id: string) => void;
}) {
  return (
    <div className="flex flex-col gap-2.5 rounded-lg border border-border-subtle bg-surface p-4">
      {/* Header */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="min-w-0 flex-1 text-sm font-semibold text-text">
          {concept.title}
        </span>
        <CategoryBadge category={concept.category} />
        {concept.status === 'seed' && (
          <span className="inline-flex items-center gap-1 text-xs font-medium text-amber-800 dark:text-amber-300">
            <Sparkles className="h-3 w-3 shrink-0" />
            seed
          </span>
        )}
        {concept.status === 'active' && (
          <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700 dark:text-emerald-300">
            <CheckCircle2 className="h-3 w-3 shrink-0" />
            active
          </span>
        )}
        {concept.stale && (
          <span className="inline-flex items-center gap-1 text-xs font-medium text-red-700 dark:text-red-300">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
            stale
            {onMarkFresh && (
              <button
                type="button"
                onClick={() => onMarkFresh(concept.id)}
                className="ml-1 rounded border border-red-600/30 bg-red-500/10 px-1.5 py-0.5 text-xs font-medium text-red-700 transition-colors hover:bg-red-500/20 dark:border-red-400/30 dark:text-red-300"
              >
                dismiss
              </button>
            )}
          </span>
        )}
        {concept.confidence != null && concept.confidence < 1.0 && (
          <span className="text-xs tabular-nums text-text-muted">
            {Math.round(concept.confidence * 100)}% conf
          </span>
        )}
      </div>

      {/* Content */}
      <p className="text-sm leading-relaxed text-text-muted">
        {concept.content}
      </p>

      {/* Anchors */}
      {concept.anchors && concept.anchors.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {concept.anchors.map((a) => (
            <span
              key={a}
              className="rounded border border-border-subtle bg-surface-raised px-2 py-0.5 font-mono text-xs text-text-muted"
            >
              {a}
            </span>
          ))}
        </div>
      )}

      {/* Tags */}
      {concept.tags && concept.tags.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {concept.tags.map((t) => (
            <span
              key={t}
              className="rounded bg-surface-raised px-2 py-0.5 text-xs text-text-muted"
            >
              #{t}
            </span>
          ))}
        </div>
      )}

      {/* Actions */}
      <div className="mt-0.5 flex items-center gap-1.5">
        {concept.status === 'seed' && (
          <>
            <Button variant="pill" tone="success" onClick={() => onApprove(concept.id)}>
              <CheckCircle2 className="h-3.5 w-3.5" />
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
          onClick={() => onDelete(concept.id)}
          className="ml-auto text-text-muted hover:text-error"
          title="Delete"
          aria-label={`Delete concept ${concept.title}`}
        >
          <Trash2 className="h-3.5 w-3.5" />
        </Button>
      </div>
    </div>
  );
}

function DetailQuestionRow({ question, onAnswer }: {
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
    <div className="flex flex-col gap-2.5 rounded-lg border border-border-subtle bg-surface-raised/50 p-4">
      <button
        type="button"
        aria-expanded={expanded}
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-start gap-2.5 text-left"
      >
        <MessageCircleQuestion className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
        <div className="min-w-0 flex-1">
          <span className="text-sm font-medium text-text">
            {question.question}
          </span>
          {question.context && (
            <p className="mt-1 text-xs leading-relaxed text-text-muted">
              {question.context}
            </p>
          )}
          {question.target_module && (
            <span className="mt-1 inline-block font-mono text-xs text-text-muted">
              Module: {question.target_module}
            </span>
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
            className="flex-1 rounded-md border border-border bg-surface px-3 py-1.5 text-sm text-text placeholder:text-text-subtle focus:outline-none focus:ring-2 focus:ring-primary"
          />
          <Button
            variant="default"
            size="sm"
            onClick={submitAnswer}
            disabled={!answerText.trim()}
            className="gap-1.5 text-xs"
          >
            <Send className="h-3.5 w-3.5" />
            Answer
          </Button>
        </div>
      )}
    </div>
  );
}

// ── Coverage Section ────────────────────────────────────────────

function CoverageSection({ stats }: { stats: ConceptStats }) {
  const pct = stats.coverage_pct ?? 0;
  const total = stats.total_modules ?? 0;
  const covered = stats.covered_modules ?? 0;
  const uncovered = total - covered;
  if (total === 0) return null;

  const pctTextTone =
    pct >= 80
      ? 'text-emerald-700 dark:text-emerald-300'
      : pct >= 50
        ? 'text-amber-800 dark:text-amber-300'
        : 'text-red-700 dark:text-red-300';

  const barTone =
    pct >= 80
      ? 'bg-emerald-600 dark:bg-emerald-400'
      : pct >= 50
        ? 'bg-amber-600 dark:bg-amber-400'
        : 'bg-red-600 dark:bg-red-400';

  return (
    <div className="rounded-lg border border-border-subtle bg-surface p-4">
      <div className="mb-2 flex items-center justify-between">
        <span className="text-sm font-semibold text-text">
          Module Coverage
        </span>
        <span className={cn('text-sm font-bold tabular-nums', pctTextTone)}>
          {pct}%
        </span>
      </div>
      <div className="mb-2 h-1.5 overflow-hidden rounded-full bg-surface-raised">
        <div
          className={cn('h-full rounded-full transition-[width] duration-300 ease-out', barTone)}
          style={{ width: `${Math.min(pct, 100)}%` }}
        />
      </div>
      <p className="text-xs text-text-muted">
        <span className="tabular-nums">{covered}</span> of <span className="tabular-nums">{total}</span> modules have concept coverage
        {uncovered > 0 && (
          <>
            {' '}— <strong className="font-semibold tabular-nums text-text">{uncovered}</strong> uncovered
          </>
        )}
      </p>
    </div>
  );
}

// ── Main Detail Component ───────────────────────────────────────

export function ConceptsDetail({
  concepts, questions, stats, loading,
  onApprove, onArchive, onDelete, onMarkFresh, onAnswerQuestion, onRefresh, onBack, onClose,
}: ConceptsDetailProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [categoryFilter, setCategoryFilter] = useState<string | null>(null);

  // Derive category list from concepts
  const categories = useMemo(() => {
    const cats = new Map<string, number>();
    for (const c of concepts) {
      cats.set(c.category, (cats.get(c.category) ?? 0) + 1);
    }
    return Array.from(cats.entries()).sort((a, b) => b[1] - a[1]);
  }, [concepts]);

  // Filter concepts
  const filtered = useMemo(() => {
    let list = concepts;
    if (statusFilter !== 'all') {
      list = list.filter((c) => c.status === statusFilter);
    }
    if (categoryFilter) {
      list = list.filter((c) => c.category === categoryFilter);
    }
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      list = list.filter((c) =>
        c.title.toLowerCase().includes(q) ||
        c.content.toLowerCase().includes(q) ||
        c.tags?.some((t) => t.toLowerCase().includes(q))
      );
    }
    return list;
  }, [concepts, statusFilter, categoryFilter, searchQuery]);

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-5 p-6 text-text">
      {/* Header */}
      <div className="flex items-center gap-3">
        {onBack && (
          <Button
            variant="ghost"
            size="sm"
            data-testid="concepts-detail-back"
            onClick={onBack}
            className="gap-1.5 shrink-0"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            <span>Back</span>
          </Button>
        )}
        <Brain className="h-6 w-6 shrink-0 text-primary" />
        <div className="min-w-0 flex-1">
          <h2 className="text-lg font-semibold text-text">
            Codebase Concepts
          </h2>
          <p className="mt-0.5 text-sm text-text-muted tabular-nums">
            {stats ? `${stats.active} active · ${stats.seeds} seeds · ${stats.stale} stale` : 'Loading...'}
          </p>
        </div>
        {onRefresh && (
          <Button
            variant="outline"
            size="sm"
            onClick={onRefresh}
            disabled={loading}
            className="gap-1.5 text-xs"
          >
            <RefreshCw className={cn('h-3.5 w-3.5', loading && 'animate-spin')} />
            Refresh
          </Button>
        )}
        {onClose && (
          <Button
            variant="ghost"
            size="icon-sm"
            data-testid="concepts-detail-close"
            onClick={onClose}
            aria-label="Close Codebase Concepts"
            title="Close Codebase Concepts"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        )}
      </div>

      {/* Coverage */}
      {stats && <CoverageSection stats={stats} />}

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex min-w-[200px] flex-1 items-center gap-2 rounded-md border border-border bg-surface-raised px-2.5 py-1.5 focus-within:ring-2 focus-within:ring-primary">
          <Search className="h-4 w-4 shrink-0 text-text-muted" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search concepts..."
            aria-label="Search concepts"
            className="flex-1 bg-transparent text-sm text-text placeholder:text-text-subtle focus:outline-none"
          />
        </div>
        <StatusFilter value={statusFilter} onChange={setStatusFilter} />
      </div>

      {/* Category pills */}
      {categories.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <Filter className="h-3.5 w-3.5 shrink-0 text-text-muted" />
          {categories.map(([cat]) => (
            <CategoryBadge
              key={cat}
              category={cat}
              active={categoryFilter === cat}
              onClick={() => setCategoryFilter(categoryFilter === cat ? null : cat)}
            />
          ))}
          {categoryFilter && (
            <button
              type="button"
              onClick={() => setCategoryFilter(null)}
              className="ml-1 text-xs font-medium text-primary hover:underline"
            >
              Clear
            </button>
          )}
        </div>
      )}

      {/* Concept list */}
      <div className="flex flex-col gap-2.5">
        {filtered.length === 0 ? (
          <div className="rounded-lg border border-border-subtle bg-surface p-10 text-center text-sm text-text-muted">
            {concepts.length === 0 ? 'No concepts yet.' : 'No concepts match your filters.'}
          </div>
        ) : (
          <>
            <div className="text-xs font-medium tabular-nums text-text-muted">
              {filtered.length} concept{filtered.length !== 1 ? 's' : ''}
              {filtered.length !== concepts.length && ` of ${concepts.length}`}
            </div>
            {filtered.map((c) => (
              <DetailConceptCard
                key={c.id}
                concept={c}
                onApprove={onApprove}
                onArchive={onArchive}
                onDelete={onDelete}
                onMarkFresh={onMarkFresh}
              />
            ))}
          </>
        )}
      </div>

      {/* Questions section */}
      {questions.length > 0 && (
        <div className="flex flex-col gap-2.5">
          <div className="flex items-center gap-2 text-sm font-semibold text-primary">
            <MessageCircleQuestion className="h-4 w-4 shrink-0" />
            Clarifying Questions ({questions.length})
          </div>
          <p className="text-xs text-text-muted">
            These questions target areas where conceptual understanding is missing. Answer them to create new concepts.
          </p>
          {questions.map((q) => (
            <DetailQuestionRow key={q.id} question={q} onAnswer={onAnswerQuestion} />
          ))}
        </div>
      )}
    </div>
  );
}
