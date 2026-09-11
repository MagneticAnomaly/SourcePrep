/**
 * Task 4 guard — the row's read-only indicator strip.
 *
 * vitest.config.ts sets `globals: false`, so describe/it/expect/afterEach are
 * imported explicitly. vitest.setup.ts pulls in
 * `@testing-library/jest-dom/vitest`, so `toBeInTheDocument` is available. The
 * include glob matches this `__tests__/` sibling, so no config change is needed.
 *
 * Four contract clauses are pinned here and nowhere else:
 *   §7  a stale `locked` is Inactive on Pro and Locked on Free — the strip runs
 *       the SAME rule as the row, never a second one.
 *   §5  the build dot is gated on `status_known`, i.e. on knowledge, never on
 *       selection. There is no `selected` prop to gate on.
 *   §6  auto-build is *configured* intent. Not "on", not "armed", not a running
 *       watcher.
 *   §5a every mark is a measured tone with no `opacity-*` modifier anywhere. The
 *       ratios live in the plan and in scripts/check-indicator-contrast.mjs; what
 *       is pinned here is the class strings those ratios were computed from, so a
 *       tone cannot drift away from its measurement unnoticed.
 *
 * Read classes off an SVG with getAttribute('class'), never `.className` — on an
 * SVGElement that is an SVGAnimatedString, and a string assertion against it
 * passes silently against nonsense.
 */
import { describe, it, expect, afterEach } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { ProjectRowIndicators } from '../ProjectRowIndicators';
import { STATUS_DOT_BASE } from '../../status/StatusBadge';
import type { ProjectSummary } from '../../../types';

afterEach(cleanup);

/**
 * The component's own source, for the two structural pins at the bottom of this
 * file. Pattern: `trace/__tests__/statsSafeState.test.ts` (anchor, `:20-27`:
 * `readFileSync(resolve(__dirname, '..', 'GraphEnrichmentPipeline.tsx'), 'utf8')`).
 * `__dirname` here is …/src/components/navigation/__tests__.
 */
const SRC = readFileSync(
  resolve(__dirname, '..', 'ProjectRowIndicators.tsx'),
  'utf8',
);

/**
 * SRC with comments removed. Both structural pins below run against THIS, not
 * against SRC: the component's prose deliberately names `opacity-60` as the
 * thing contract §5a forbids, and an assertion that made that sentence
 * unwritable would be a worse outcome than the defect it guards.
 */
const CODE = SRC.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/[^\n]*/g, '');

const project = (over: Partial<ProjectSummary> = {}): ProjectSummary => ({
  id: 'p1',
  name: 'Demo',
  path: '/tmp/demo',
  mode: 'standalone',
  status: 'pending',
  activity_status: 'active',
  priority_level: 'none',
  auto_rebuild_enabled: false,
  status_known: false,
  ...over,
});

const classOf = (el: Element) => el.getAttribute('class') ?? '';

describe('ProjectRowIndicators — activity, under the row\'s own rule', () => {
  it('announces an active project, and shows nothing else on a brand-new one', () => {
    // The cold state: added a moment ago, never selected. activity_status comes
    // back "active", nothing is configured, and status_known is false, so the
    // whole strip is one blue dot. That is the §5 decision working — show
    // nothing rather than a false 'pending'.
    render(<ProjectRowIndicators project={project()} isPro={false} />);
    expect(screen.getByRole('img', { name: 'Active' })).toBeInTheDocument();
    expect(screen.queryAllByRole('img')).toHaveLength(1);
  });

  it('announces an inactive project', () => {
    render(
      <ProjectRowIndicators project={project({ activity_status: 'inactive' })} isPro={false} />,
    );
    expect(screen.getByRole('img', { name: 'Inactive' })).toBeInTheDocument();
  });

  it('announces a locked project on the Free tier', () => {
    render(
      <ProjectRowIndicators project={project({ activity_status: 'locked' })} isPro={false} />,
    );
    const lock = screen.getByRole('img', { name: 'Locked' });
    expect(lock).toBeInTheDocument();
    // §5a: --text-subtle is 2.71:1 on the light ground. --text-muted is 4.70.
    expect(classOf(lock)).toContain('text-text-muted');
    expect(classOf(lock)).not.toContain('text-text-subtle');
  });

  it('shows Inactive, not Locked, for a stale locked project on Pro', () => {
    render(
      <ProjectRowIndicators project={project({ activity_status: 'locked' })} isPro />,
    );
    expect(screen.getByRole('img', { name: 'Inactive' })).toBeInTheDocument();
    expect(screen.queryByRole('img', { name: 'Locked' })).toBeNull();
  });

  it('treats a missing activity_status as active', () => {
    render(
      <ProjectRowIndicators project={project({ activity_status: undefined })} isPro={false} />,
    );
    expect(screen.getByRole('img', { name: 'Active' })).toBeInTheDocument();
  });
});

describe('ProjectRowIndicators — configuration', () => {
  it('hides the auto-run glyph when auto-run is off', () => {
    render(<ProjectRowIndicators project={project()} isPro={false} />);
    expect(screen.queryByRole('img', { name: /auto-run/i })).toBeNull();
  });

  it('announces auto-run as on, never as armed or running', () => {
    render(
      <ProjectRowIndicators project={project({ auto_rebuild_enabled: true })} isPro={false} />,
    );
    // Amendment A1: the per-project flag is a live control now, but the row
    // indicator still distinguishes configured from running — the watcher
    // starts from a separate flag, so this label may not claim it.
    const glyph = screen.getByRole('img', { name: 'Auto-run on' });
    expect(glyph).toBeInTheDocument();
    expect(screen.queryByRole('img', { name: /armed|running|watching/i })).toBeNull();
    expect(classOf(glyph)).toContain('text-text-muted'); // 4.70 / 5.78
  });

  it('shows no priority glyph at level none', () => {
    render(<ProjectRowIndicators project={project()} isPro={false} />);
    expect(screen.queryByRole('img', { name: /priority/i })).toBeNull();
  });

  it('announces a boosted project', () => {
    render(
      <ProjectRowIndicators project={project({ priority_level: 'boost' })} isPro={false} />,
    );
    const star = screen.getByRole('img', { name: 'Boosted priority' });
    expect(star).toBeInTheDocument();
    expect(classOf(star)).toContain('fill-primary'); // 5.17 / 4.07
  });

  it('announces an exclusive project distinctly from a boosted one', () => {
    render(
      <ProjectRowIndicators project={project({ priority_level: 'exclusive' })} isPro={false} />,
    );
    const star = screen.getByRole('img', { name: 'Exclusive priority' });
    expect(star).toBeInTheDocument();
    // Contract §4's corrected glow: --color-primary does not exist.
    expect(classOf(star)).toContain('drop-shadow-[0_0_4px_hsl(var(--primary))]');
  });

  it('falls back to the legacy is_starred flag when priority_level is absent', () => {
    render(
      <ProjectRowIndicators
        project={project({ priority_level: undefined, is_starred: true })}
        isPro={false}
      />,
    );
    expect(screen.getByRole('img', { name: 'Boosted priority' })).toBeInTheDocument();
  });
});

describe('ProjectRowIndicators — queued behind an exclusive holder', () => {
  it('flags a project queued behind the holder, at full strength', () => {
    render(<ProjectRowIndicators project={project()} isPro={false} deprioritized />);
    const glyph = screen.getByRole('img', { name: 'Queued behind an exclusive project' });
    expect(glyph).toBeInTheDocument();
    // Contract §5a names this mark: no opacity-60. With it, --error measures
    // 2.30 light / 2.17 dark; without it, 3.78 / 3.88. It is also the one
    // signal preserved from the deleted star, so it cannot be the faintest
    // thing on the row.
    expect(classOf(glyph)).toContain('text-error');
    expect(classOf(glyph)).not.toMatch(/opacity-/);
  });

  it('flags nothing when no project holds exclusive', () => {
    render(<ProjectRowIndicators project={project()} isPro={false} />);
    expect(screen.queryByRole('img', { name: /queued/i })).toBeNull();
  });

  it('keeps the queued label clear of the word "priority"', () => {
    // The row's old tooltip was 'Queued — another project has exclusive
    // priority'. Reinstating that string here would make every /priority/i
    // assertion above ambiguous.
    render(<ProjectRowIndicators project={project()} isPro={false} deprioritized />);
    expect(screen.queryByRole('img', { name: /priority/i })).toBeNull();
  });

  it('leaves a project that holds its own priority level unflagged', () => {
    render(
      <ProjectRowIndicators
        project={project({ priority_level: 'boost' })}
        isPro={false}
        deprioritized
      />,
    );
    expect(screen.queryByRole('img', { name: /queued/i })).toBeNull();
    expect(screen.getByRole('img', { name: 'Boosted priority' })).toBeInTheDocument();
  });
});

describe('ProjectRowIndicators — build status', () => {
  it('hides build status while the status is unknown', () => {
    render(
      <ProjectRowIndicators
        project={project({ status: 'fresh', status_known: false })}
        isPro={false}
      />,
    );
    expect(screen.queryByRole('img', { name: 'Fresh' })).toBeNull();
    expect(screen.queryByRole('img', { name: 'Pending' })).toBeNull();
  });

  it('shows build status on any row whose status is known', () => {
    render(
      <ProjectRowIndicators
        project={project({ status: 'fresh', status_known: true })}
        isPro={false}
      />,
    );
    expect(screen.getByRole('img', { name: 'Fresh' })).toBeInTheDocument();
  });

  it('shows a building project with no notion of selection anywhere', () => {
    render(
      <ProjectRowIndicators
        project={project({ status: 'building', status_known: true })}
        isPro={false}
      />,
    );
    expect(screen.getByRole('img', { name: 'Building' })).toBeInTheDocument();
  });

  it('separates the two dots with a visible rule that is not announced', () => {
    const { container } = render(
      <ProjectRowIndicators
        project={project({ status: 'fresh', status_known: true })}
        isPro={false}
      />,
    );
    const rule = container.querySelector('[aria-hidden="true"]');
    expect(rule).not.toBeNull();
    // §5a: bg-border measures 1.33:1 on the light ground — a separator nobody
    // can see does not separate anything. bg-text-muted is 4.70.
    expect(classOf(rule as Element)).toContain('bg-text-muted');
    // Exactly two: the activity dot and the build dot. The rule is not one.
    expect(screen.queryAllByRole('img')).toHaveLength(2);
  });
});

describe('ProjectRowIndicators — collapsed rail', () => {
  it('wraps to three columns and drops the separating rule when collapsed', () => {
    const { container } = render(
      <ProjectRowIndicators
        project={project({ status: 'fresh', status_known: true })}
        isPro={false}
        collapsed
      />,
    );
    const strip = container.firstElementChild as HTMLElement;
    expect(strip.className.split(/\s+/)).toContain('grid-cols-3');
    expect(container.querySelector('[aria-hidden="true"]')).toBeNull();
  });

  it('does not wrap when expanded', () => {
    const { container } = render(
      <ProjectRowIndicators project={project()} isPro={false} />,
    );
    const strip = container.firstElementChild as HTMLElement;
    expect(strip.className.split(/\s+/)).toContain('grid-cols-6');
  });

  it('announces every indicator it announces when expanded', () => {
    render(
      <ProjectRowIndicators
        project={project({
          auto_rebuild_enabled: true,
          priority_level: 'boost',
          status: 'fresh',
          status_known: true,
        })}
        isPro={false}
        collapsed
      />,
    );
    for (const name of ['Active', 'Auto-run on', 'Boosted priority', 'Fresh']) {
      expect(screen.getByRole('img', { name })).toBeInTheDocument();
    }
  });
});

describe('ProjectRowIndicators — contract', () => {
  it('renders no interactive element, and no mark at reduced opacity', () => {
    const { container } = render(
      <ProjectRowIndicators
        project={project({
          auto_rebuild_enabled: true,
          priority_level: 'exclusive',
          status: 'building',
          status_known: true,
        })}
        isPro={false}
        deprioritized
      />,
    );
    expect(screen.queryAllByRole('button')).toHaveLength(0);
    expect(screen.queryAllByRole('switch')).toHaveLength(0);
    expect(screen.queryAllByRole('link')).toHaveLength(0);
    // Contract §5a, the durable guard: an opacity modifier composites a mark
    // toward its ground and destroys the measured ratio. This renders every
    // mark the strip has at once, so one sweep covers all of them.
    for (const el of Array.from(container.querySelectorAll('*'))) {
      expect(classOf(el), `${el.tagName} carries an opacity modifier`).not.toMatch(
        /(?:^|\s|:)opacity-/,
      );
    }
  });

  it('paints the activity dot with the shared geometry and its pinned tone', () => {
    // Contract §2 / Task 3 hand-off #1: this dot sits beside StatusBadge's, so
    // it reuses STATUS_DOT_BASE and keeps the active tone Task 3's
    // non-collision test asserts no build-status tone may resolve to. The loop
    // over the constant is deliberate — hard-coding the tokens here would be
    // the geometry re-typed in a second place, which is what §2 forbids.
    render(<ProjectRowIndicators project={project()} isPro={false} />);
    const dot = screen.getByRole('img', { name: 'Active' });
    const classes = classOf(dot).split(/\s+/);
    for (const token of STATUS_DOT_BASE.split(' ')) {
      expect(classes).toContain(token);
    }
    expect(classes).toContain('bg-primary');   // 5.17 light / 4.07 dark
    expect(classes).toContain('border-primary');
  });

  it('paints the inactive dot with the other measured tone', () => {
    render(
      <ProjectRowIndicators project={project({ activity_status: 'inactive' })} isPro={false} />,
    );
    const classes = classOf(screen.getByRole('img', { name: 'Inactive' })).split(/\s+/);
    expect(classes).toContain('bg-transparent');
    // §5a: border-text-subtle is 2.71:1 on white and fails. --text-muted is 4.70.
    expect(classes).toContain('border-text-muted');
    expect(classes).not.toContain('border-text-subtle');
  });

  it('imports the dot geometry instead of re-typing it', () => {
    // Contract §2, as a structural pin rather than a rendered one: the test
    // above passes just as happily against a hand-typed copy of the same
    // tokens, and a copy is exactly the defect — Task 3 has already moved this
    // string once (8px -> 10px + ring), and a second copy would have silently
    // desynced the two neighbouring dots that day.
    expect(CODE).toMatch(
      /import \{[^}]*\bSTATUS_DOT_BASE\b[^}]*\} from '\.\.\/status\/StatusBadge';/,
    );
    for (const token of ['w-2.5', 'h-2.5', 'rounded-full', 'ring-1', 'ring-surface']) {
      expect(CODE, `${token} is re-typed; compose STATUS_DOT_BASE instead`).not.toContain(
        token,
      );
    }
  });

  it('carries no opacity modifier in its own source', () => {
    // The render sweep above only sees the marks one fixture happens to
    // produce. This sees every class string in the file, including a branch a
    // future edit adds and nothing renders yet.
    expect(CODE).not.toMatch(/opacity-\d/);
  });
});
