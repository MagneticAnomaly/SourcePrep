import { useState, useEffect, useRef, type ReactNode, type KeyboardEvent } from 'react';
import {
  LayoutDashboard,
  Compass,
  ShieldCheck,
  FolderTree,
  FolderPlus,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  Sun,
  Moon,
  Monitor,
  Cpu,
  ArrowLeft,
  X,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { BannerStack } from './BannerStack';
import { RightAuxPane, type RightAuxTabDef } from './RightAuxPane';
import type {
  RightAuxTab,
  WorkspaceBanner,
  WorkspaceColorModePreference,
  WorkspaceNavBadge,
  WorkspaceSection,
  WorkspaceSubTabItem,
} from './types';

export interface WorkspaceAIGatewayPill {
  label: string;
  status: 'ready' | 'active' | 'degraded' | 'offline';
  activeWorkers?: number;
}

export interface WorkspaceShellProps {
  /** Optional brand title/logo for the top of the left rail. */
  brand?: ReactNode;
  /** Project list / switcher rendered inside the Left Rail. */
  projectsSlot: ReactNode | ((ctx: { collapsed: boolean; isNarrow: boolean }) => ReactNode);
  /** Trigger to add a new project (surfaced at the top of Projects in the Left Rail). */
  onAddProject?: () => void;
  /** Active top-level workspace section (`overview` | `pipeline` | `scope` | `explore` | `health`). */
  activeSection: WorkspaceSection;
  onSectionChange: (section: WorkspaceSection) => void;
  /** Optional live status badges rendered on primary view tabs. */
  navBadges?: Partial<Record<WorkspaceSection, WorkspaceNavBadge>>;
  /** Optional sub-tabs rendered directly below the ProjectHeader (e.g. Explore or Health). */
  subTabs?: WorkspaceSubTabItem[];
  activeSubTab?: string;
  onSubTabChange?: (subTabId: string) => void;
  /** Optional stage-bar Back handler (steps back through view history). */
  onBack?: () => void;
  /** Label shown on the stage Back button (defaults to "Back"). */
  backLabel?: string;
  /** Tooltip / aria-label override for the stage Back button. */
  backTitle?: string;
  /** Optional stage-bar Close handler (exits directly to Overview). */
  onCloseStageView?: () => void;
  /** Sticky ProjectHeader rendered at the top of the primary stage. */
  header?: ReactNode | ((ctx: { isNarrow: boolean; tabsSlot: ReactNode }) => ReactNode);
  /** Render the primary project view tabs inside `ProjectHeader` via `tabsSlot` instead of a standalone bar. */
  renderStageTabsInHeader?: boolean;
  /** Persistent always-visible, default-minified Graph Enrichment pipeline dock rendered directly below header. */
  pipelineDock?: ReactNode;
  /** Keyboard `g p` toggle callback for `pipelineDock` when present. */
  onTogglePipelineDock?: () => void;
  /** In-flow priority system banners (BannerStack). */
  banners?: WorkspaceBanner[];
  /** Primary stage content for the selected view. */
  children: ReactNode;
  /** Right Auxiliary Pane state & content. */
  auxOpen: boolean;
  auxTab: RightAuxTab;
  onAuxTabChange: (tab: RightAuxTab) => void;
  onAuxOpenChange: (open: boolean) => void;
  auxTabs?: RightAuxTabDef[];
  auxTitle?: string;
  auxContent?: ReactNode;
  /** Left rail footer AI Gateway status pill. */
  aiGateway?: WorkspaceAIGatewayPill;
  onOpenAiGateway?: () => void;
  /** Current color mode for the Left Rail footer toggle. */
  colorMode?: 'light' | 'dark';
  onToggleColorMode?: () => void;
  /** Preferred 3-way color mode (Dark / Light / Computer setting). */
  colorModePreference?: WorkspaceColorModePreference;
  onColorModePreferenceChange?: (mode: WorkspaceColorModePreference) => void;
  /** Open Settings overlay (`g s` in browser; `⌘,` in Tauri). */
  onOpenSettings: () => void;
  /** Controlled or uncontrolled left rail collapsed state. */
  sidebarCollapsed?: boolean;
  onSidebarCollapsedChange?: (collapsed: boolean) => void;
  /** Force narrow/200%-zoom layout (useful for Storybook & unit testing). */
  forceNarrow?: boolean;
  className?: string;
}

const STAGE_NAV_ITEMS: Array<{
  id: WorkspaceSection;
  label: string;
  shortcut: string;
  icon: typeof LayoutDashboard;
}> = [
  { id: 'overview', label: 'Overview', shortcut: 'g o', icon: LayoutDashboard },
  { id: 'scope', label: 'Knowledge Scope', shortcut: 'g f', icon: FolderTree },
  { id: 'explore', label: 'Explore', shortcut: 'g e', icon: Compass },
  { id: 'health', label: 'Knowledge Health', shortcut: 'g h', icon: ShieldCheck },
];

const SECTION_LABELS: Record<WorkspaceSection, string> = {
  overview: 'Overview',
  pipeline: 'Graph Enrichment',
  scope: 'Knowledge Scope',
  explore: 'Explore',
  health: 'Knowledge Health',
};

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return (
    tag === 'INPUT' ||
    tag === 'TEXTAREA' ||
    tag === 'SELECT' ||
    target.isContentEditable
  );
}

/**
 * WorkspaceShell
 *
 * Antigravity 2.0 / Claude Desktop-inspired 3-zone desktop shell:
 * - Zone 1: Single collapsible Left Rail (240px expanded / 64px icon rail;
 *   auto-collapses <960px with overlay sheet expand for WCAG 1.4.10 200% zoom).
 * - Zone 2: Focused Primary Stage (sticky ProjectHeader + optional single-row
 *   accessible sub-tab bar + generous view canvas).
 * - Zone 3: Contextual Right Auxiliary Pane (380px flex-push >=960px; fixed
 *   slide-over overlay with backdrop <960px).
 * - Top in-flow `BannerStack` (never fixed/occluding).
 */
export function WorkspaceShell({
  brand,
  projectsSlot,
  onAddProject,
  activeSection,
  onSectionChange,
  navBadges,
  subTabs,
  activeSubTab,
  onSubTabChange,
  onBack,
  backLabel = 'Back',
  backTitle,
  onCloseStageView,
  header,
  renderStageTabsInHeader = false,
  pipelineDock,
  onTogglePipelineDock,
  banners = [],
  children,
  auxOpen,
  auxTab,
  onAuxTabChange,
  onAuxOpenChange,
  auxTabs,
  auxTitle,
  auxContent,
  aiGateway,
  onOpenAiGateway,
  colorMode = 'dark',
  onToggleColorMode,
  colorModePreference,
  onColorModePreferenceChange,
  onOpenSettings,
  sidebarCollapsed: controlledCollapsed,
  onSidebarCollapsedChange,
  forceNarrow = false,
  className,
}: WorkspaceShellProps) {
  const [uncontrolledCollapsed, setUncontrolledCollapsed] = useState(false);
  const [narrowViewport, setNarrowViewport] = useState(forceNarrow);
  const [narrowRailExpanded, setNarrowRailExpanded] = useState(false);
  const subTabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const chordRef = useRef<{ key: string; at: number } | null>(null);

  const isNarrow = forceNarrow || narrowViewport;
  const collapsed = controlledCollapsed ?? uncontrolledCollapsed;
  const effectiveRailCollapsed = isNarrow ? !narrowRailExpanded : collapsed;

  const toggleRail = () => {
    if (isNarrow) {
      setNarrowRailExpanded((v) => !v);
      return;
    }
    const next = !collapsed;
    if (onSidebarCollapsedChange) onSidebarCollapsedChange(next);
    else setUncontrolledCollapsed(next);
  };

  useEffect(() => {
    if (forceNarrow || typeof window === 'undefined' || !window.matchMedia) return;
    const mq = window.matchMedia('(max-width: 960px)');
    const sync = () => {
      setNarrowViewport(mq.matches);
      if (!mq.matches) setNarrowRailExpanded(false);
    };
    sync();
    mq.addEventListener('change', sync);
    return () => mq.removeEventListener('change', sync);
  }, [forceNarrow]);

  // Browser-safe keyboard navigation:
  // - Ctrl+` toggles Right Aux Logs
  // - g o / g p / g f (or g c) / g e / g h switches top-level sections
  // - g l toggles Right Aux Logs
  // - g s opens Settings
  useEffect(() => {
    const onKeyDown = (e: globalThis.KeyboardEvent) => {
      if (isEditableTarget(e.target)) return;
      if (document.querySelector('[role="dialog"][aria-modal="true"],[role="alertdialog"]')) {
        return;
      }

      if (e.ctrlKey && !e.metaKey && !e.altKey && e.key === '`') {
        e.preventDefault();
        if (auxOpen && auxTab === 'logs') {
          onAuxOpenChange(false);
        } else {
          onAuxTabChange('logs');
          onAuxOpenChange(true);
        }
        return;
      }

      if (e.metaKey || e.ctrlKey || e.altKey) return;

      if (e.key === 'Escape') {
        if (e.defaultPrevented) return;
        if (document.querySelector('[role="dialog"][aria-modal="true"],[role="alertdialog"],[role="menu"]')) {
          return;
        }
        if (document.querySelector('[data-escape-layer="inner"]')) {
          return;
        }
        if (auxOpen) return;
        if (narrowRailExpanded) {
          e.preventDefault();
          setNarrowRailExpanded(false);
          return;
        }
        if (activeSection !== 'overview') {
          e.preventDefault();
          if (onCloseStageView) onCloseStageView();
          else onSectionChange('overview');
        }
        return;
      }

      const now = Date.now();
      const key = e.key.toLowerCase();
      if (key === 'g') {
        chordRef.current = { key: 'g', at: now };
        return;
      }
      if (chordRef.current?.key === 'g' && now - chordRef.current.at < 900) {
        chordRef.current = null;
        if (key === 'o') {
          e.preventDefault();
          onSectionChange('overview');
        } else if (key === 'p') {
          e.preventDefault();
          if (onTogglePipelineDock) onTogglePipelineDock();
          else onSectionChange('pipeline');
        } else if (key === 'f' || key === 'k' || key === 'c') {
          e.preventDefault();
          onSectionChange('scope');
        } else if (key === 'e') {
          e.preventDefault();
          onSectionChange('explore');
        } else if (key === 'h') {
          e.preventDefault();
          onSectionChange('health');
        } else if (key === 'l') {
          e.preventDefault();
          if (auxOpen && auxTab === 'logs') onAuxOpenChange(false);
          else {
            onAuxTabChange('logs');
            onAuxOpenChange(true);
          }
        } else if (key === 's') {
          e.preventDefault();
          onOpenSettings();
        }
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [activeSection, auxOpen, auxTab, narrowRailExpanded, onAuxOpenChange, onAuxTabChange, onCloseStageView, onOpenSettings, onSectionChange, onTogglePipelineDock]);

  const handleSubTabKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!subTabs || !subTabs.length || !onSubTabChange) return;
    const idx = subTabs.findIndex((t) => t.id === activeSubTab);
    if (idx < 0) return;
    let next = idx;
    if (e.key === 'ArrowRight') next = (idx + 1) % subTabs.length;
    else if (e.key === 'ArrowLeft') next = (idx - 1 + subTabs.length) % subTabs.length;
    else if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = subTabs.length - 1;
    else return;
    e.preventDefault();
    onSubTabChange(subTabs[next].id);
    subTabRefs.current[next]?.focus();
  };

  const gatewayDotColor =
    aiGateway?.status === 'offline'
      ? 'bg-error'
      : aiGateway?.status === 'degraded'
        ? 'bg-warning'
        : aiGateway?.status === 'active'
          ? 'bg-primary motion-safe:animate-pulse'
          : 'bg-success';

  const tabsSlot = (
    <nav
      aria-label="Project views"
      data-testid="project-views-nav"
      className="flex items-center gap-1 overflow-x-auto"
    >
      {STAGE_NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = activeSection === item.id;
        const badge = navBadges?.[item.id];
        const badgePillClass =
          badge?.tone === 'warning'
            ? 'bg-warning-muted text-warning-foreground border border-warning/35'
            : badge?.tone === 'error'
              ? 'bg-error-muted text-error-foreground border border-error/35'
              : badge?.tone === 'active'
                ? 'bg-primary/15 text-primary border border-primary/35'
                : 'bg-surface-raised text-text-muted';
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => {
              onSectionChange(item.id);
              if (isNarrow) setNarrowRailExpanded(false);
            }}
            aria-current={active ? 'page' : undefined}
            title={`${item.label} (${item.shortcut})`}
            data-testid={`workspace-nav-${item.id}`}
            className={cn(
              'relative inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium whitespace-nowrap transition-colors shrink-0 rounded-t-md',
              'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
              active
                ? 'text-primary after:content-[""] after:absolute after:inset-x-1 after:bottom-0 after:border-b-2 after:border-primary'
                : 'text-text-muted hover:text-text hover:bg-surface-raised/60',
            )}
          >
            <Icon className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
            <span>{item.label}</span>
            {badge && (
              <span
                data-testid={`workspace-nav-badge-${item.id}`}
                className={cn(
                  'px-1.5 py-0.5 rounded-full text-xs font-mono font-semibold tabular-nums shrink-0',
                  badgePillClass,
                )}
              >
                {badge.count}
              </span>
            )}
          </button>
        );
      })}
    </nav>
  );

  const resolvedProjectsSlot =
    typeof projectsSlot === 'function'
      ? projectsSlot({ collapsed: effectiveRailCollapsed, isNarrow })
      : projectsSlot;
  const resolvedHeader = typeof header === 'function' ? header({ isNarrow, tabsSlot }) : header;
  const showStageViewBar = Boolean(subTabs && subTabs.length > 0 && onSubTabChange) || activeSection === 'pipeline';

  const railContent = (
    <aside
      data-testid="workspace-left-rail"
      aria-label="Workspace navigation"
      className={cn(
        'flex flex-col h-full bg-background border-r border-border shrink-0 select-none transition-[width] duration-150',
        effectiveRailCollapsed ? 'w-16' : 'w-[240px]',
        isNarrow && narrowRailExpanded && 'fixed inset-y-0 left-0 z-[50] shadow-xl',
      )}
    >
      {/* Top Brand + Collapse Toggle */}
      <div
        className={cn(
          'flex items-center h-[52px] px-3 border-b border-border shrink-0',
          effectiveRailCollapsed ? 'justify-center' : 'justify-between gap-2',
        )}
      >
        {!effectiveRailCollapsed && (
          <div className="flex items-center gap-2 min-w-0">
            {brand ?? (
              <span className="font-semibold text-sm tracking-tight text-text truncate">
                SourcePrep
              </span>
            )}
          </div>
        )}
        <button
          type="button"
          onClick={toggleRail}
          aria-label={effectiveRailCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          title={effectiveRailCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="p-1.5 rounded-md text-text-muted hover:text-text hover:bg-surface-raised transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          {effectiveRailCollapsed ? (
            <PanelLeftOpen className="w-4 h-4" aria-hidden="true" />
          ) : (
            <PanelLeftClose className="w-4 h-4" aria-hidden="true" />
          )}
        </button>
      </div>

      {/* Projects-First List Slot */}
      <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
        {effectiveRailCollapsed ? (
          onAddProject && (
            <div className="px-2 pt-2.5 pb-1.5 shrink-0 flex justify-center border-b border-border-subtle">
              <button
                type="button"
                onClick={onAddProject}
                data-testid="rail-add-project"
                aria-label="Add project"
                title="Add project"
                className="p-2 rounded-md border border-border-subtle bg-surface text-text-muted hover:text-text hover:bg-surface-raised transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <FolderPlus className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
          )
        ) : (
          <div className="flex items-center justify-between px-3.5 pt-3 pb-2 border-b border-border-subtle shrink-0">
            <span className="text-xs font-semibold text-text-muted">Projects</span>
            {onAddProject && (
              <button
                type="button"
                onClick={onAddProject}
                data-testid="rail-add-project"
                aria-label="Add project"
                title="Add project"
                className="inline-flex items-center gap-1 h-6 px-2 rounded-md border border-border-subtle bg-surface text-xs font-medium text-text-muted hover:text-text hover:bg-surface-raised transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <FolderPlus className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Add</span>
              </button>
            )}
          </div>
        )}
        <div className="flex-1 min-h-0 overflow-y-auto">{resolvedProjectsSlot}</div>
      </div>

      {/* Footer Anchor: AI Gateway pill + Light/Dark toggle + Settings */}
      <div className="shrink-0 border-t border-border p-2 space-y-1 bg-background">
        {aiGateway && (
          <button
            type="button"
            onClick={onOpenAiGateway}
            title={effectiveRailCollapsed ? `AI Gateway: ${aiGateway.label}` : 'Open AI Gateway & Concurrency'}
            data-testid="rail-ai-gateway"
            className={cn(
              'w-full flex items-center rounded-md text-xs font-medium text-text-muted hover:text-text hover:bg-surface-raised transition-colors',
              'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
              effectiveRailCollapsed ? 'justify-center p-2' : 'justify-between px-2.5 py-2 gap-2',
            )}
          >
            <span className="flex items-center gap-2 min-w-0">
              <span className={cn('w-2 h-2 rounded-full shrink-0', gatewayDotColor)} aria-hidden="true" />
              {!effectiveRailCollapsed && (
                <span className="truncate text-text">{aiGateway.label}</span>
              )}
            </span>
            {!effectiveRailCollapsed && (
              <Cpu className="w-3.5 h-3.5 text-text-subtle shrink-0" aria-hidden="true" />
            )}
          </button>
        )}

        <div
          className={cn(
            'flex items-center gap-1',
            effectiveRailCollapsed ? 'flex-col' : 'justify-between',
          )}
        >
          <button
            type="button"
            onClick={onOpenSettings}
            title="Settings (g s)"
            data-testid="rail-settings-button"
            className={cn(
              'flex items-center rounded-md text-xs font-medium text-text-muted hover:text-text hover:bg-surface-raised transition-colors',
              'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
              effectiveRailCollapsed ? 'justify-center p-2 w-full' : 'flex-1 px-2.5 py-2 gap-2',
            )}
          >
            <Settings className="w-4 h-4 shrink-0" aria-hidden="true" />
            {!effectiveRailCollapsed && <span>Settings</span>}
          </button>

          {onColorModePreferenceChange ? (
            (() => {
              const pref: WorkspaceColorModePreference = colorModePreference ?? colorMode;
              const nextPref: WorkspaceColorModePreference =
                pref === 'dark' ? 'light' : pref === 'light' ? 'system' : 'dark';
              const cycleTitle =
                pref === 'dark'
                  ? 'Color mode: Dark (click for Light)'
                  : pref === 'light'
                    ? 'Color mode: Light (click for System)'
                    : 'Color mode: System (click for Dark)';
              return effectiveRailCollapsed ? (
                <button
                  type="button"
                  onClick={() => onColorModePreferenceChange(nextPref)}
                  aria-label={cycleTitle}
                  title={cycleTitle}
                  data-testid="rail-theme-cycle"
                  className="p-2 rounded-md text-text-muted hover:text-text hover:bg-surface-raised transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  {pref === 'dark' ? (
                    <Moon className="w-4 h-4" aria-hidden="true" />
                  ) : pref === 'light' ? (
                    <Sun className="w-4 h-4" aria-hidden="true" />
                  ) : (
                    <Monitor className="w-4 h-4" aria-hidden="true" />
                  )}
                </button>
              ) : (
                <div
                  role="radiogroup"
                  aria-label="Color mode"
                  data-testid="rail-theme-group"
                  className="inline-flex items-center rounded-md border border-border-subtle bg-surface p-0.5 gap-0.5 shrink-0"
                >
                  {(
                    [
                      { value: 'dark', icon: Moon, label: 'Dark mode', title: 'Dark mode (default)' },
                      { value: 'light', icon: Sun, label: 'Light mode', title: 'Light mode' },
                      { value: 'system', icon: Monitor, label: 'System theme', title: 'Match system setting' },
                    ] as const
                  ).map((opt) => {
                    const Icon = opt.icon;
                    const selected = pref === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        role="radio"
                        aria-checked={selected}
                        aria-label={opt.label}
                        title={opt.title}
                        data-testid={`rail-theme-${opt.value}`}
                        onClick={() => onColorModePreferenceChange(opt.value)}
                        className={cn(
                          'p-1.5 rounded transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                          selected
                            ? 'bg-surface-raised text-primary shadow-sm'
                            : 'text-text-muted hover:text-text',
                        )}
                      >
                        <Icon className="w-3.5 h-3.5" aria-hidden="true" />
                      </button>
                    );
                  })}
                </div>
              );
            })()
          ) : (
            onToggleColorMode && (
              <button
                type="button"
                onClick={onToggleColorMode}
                aria-label={colorMode === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                title={colorMode === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                data-testid="rail-theme-toggle"
                className="p-2 rounded-md text-text-muted hover:text-text hover:bg-surface-raised transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                {colorMode === 'dark' ? (
                  <Sun className="w-4 h-4" aria-hidden="true" />
                ) : (
                  <Moon className="w-4 h-4" aria-hidden="true" />
                )}
              </button>
            )
          )}
        </div>
      </div>
    </aside>
  );

  return (
    <div
      data-testid="workspace-shell"
      data-narrow={isNarrow ? 'true' : 'false'}
      className={cn('flex flex-col h-dvh w-full bg-background text-text overflow-hidden font-sans', className)}
    >
      {/* Unified in-flow BannerStack above shell */}
      <BannerStack banners={banners} />

      {/* 3-Zone Workspace Body */}
      <div className="flex-1 min-h-0 flex relative overflow-hidden">
        {/* Zone 1: Single Collapsible Left Rail */}
        {isNarrow && narrowRailExpanded && (
          <div
            className="fixed inset-0 z-[45] bg-black/40"
            onClick={() => setNarrowRailExpanded(false)}
            aria-hidden="true"
          />
        )}
        {railContent}

        {/* Zone 2: Focused Primary Stage */}
        <div className="flex-1 min-w-0 min-h-0 flex flex-col bg-background">
          {resolvedHeader}

          {!renderStageTabsInHeader && (
            <div className="px-4 border-b border-border bg-surface shrink-0">
              {tabsSlot}
            </div>
          )}

          {pipelineDock}

          {/* Unified StageViewBar for tabbed sections (Explore / Knowledge Health) */}
          {showStageViewBar && (
            <div
              data-testid="stage-view-bar"
              className="flex items-center gap-2 px-4 min-h-[40px] border-b border-border bg-surface shrink-0"
            >
              <button
                type="button"
                data-testid="stage-view-back"
                onClick={() => (onBack ? onBack() : onSectionChange('overview'))}
                aria-label={backTitle ?? `Back (${backLabel})`}
                title={backTitle ?? backLabel}
                className={cn(
                  'inline-flex items-center gap-1.5 h-7 px-2 rounded-md text-xs font-medium text-text-muted hover:text-text hover:bg-surface-raised transition-colors shrink-0',
                  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                )}
              >
                <ArrowLeft className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                <span>{backLabel}</span>
              </button>

              <span className="h-4 w-px bg-border shrink-0" aria-hidden="true" />

              <div className="flex-1 min-w-0 flex items-center overflow-x-auto">
                {subTabs && subTabs.length > 0 && onSubTabChange ? (
                  <div
                    role="tablist"
                    aria-label={`${activeSection} views`}
                    onKeyDown={handleSubTabKeyDown}
                    className="flex items-center gap-1 min-w-0"
                  >
                    {subTabs.map((tab, i) => {
                      const selected = tab.id === activeSubTab;
                      return (
                        <button
                          key={tab.id}
                          ref={(el) => {
                            subTabRefs.current[i] = el;
                          }}
                          type="button"
                          role="tab"
                          id={`stage-tab-${tab.id}`}
                          aria-selected={selected}
                          tabIndex={selected ? 0 : -1}
                          onClick={() => onSubTabChange(tab.id)}
                          className={cn(
                            'relative inline-flex items-center gap-1.5 px-3 py-2.5 text-xs font-medium whitespace-nowrap transition-colors shrink-0',
                            'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary',
                            selected
                              ? 'text-primary after:content-[""] after:absolute after:inset-x-1 after:bottom-0 after:border-b-2 after:border-primary'
                              : 'text-text-muted hover:text-text',
                          )}
                        >
                          {tab.icon}
                          <span>{tab.label}</span>
                          {tab.badge != null && (
                            <span className="px-1.5 py-0.5 rounded-full bg-surface-raised text-text-muted text-xs font-mono tabular-nums">
                              {tab.badge}
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <span
                    data-testid="stage-view-title"
                    className="px-2 py-2 text-xs font-semibold text-text truncate"
                  >
                    {SECTION_LABELS[activeSection] ?? activeSection}
                  </span>
                )}
              </div>

              <button
                type="button"
                data-testid="stage-view-close"
                onClick={() => (onCloseStageView ? onCloseStageView() : onSectionChange('overview'))}
                aria-label="Close view and return to Overview"
                title="Close view (Esc)"
                className={cn(
                  'inline-flex items-center justify-center w-7 h-7 rounded-md text-text-muted hover:text-text hover:bg-surface-raised transition-colors shrink-0',
                  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                )}
              >
                <X className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
          )}

          {/* Primary Stage Content */}
          <main className="flex-1 min-h-0 overflow-y-auto bg-background">
            {children}
          </main>
        </div>

        {/* Zone 3: Contextual Right Auxiliary Pane */}
        <RightAuxPane
          open={auxOpen}
          activeTab={auxTab}
          onTabChange={onAuxTabChange}
          onClose={() => onAuxOpenChange(false)}
          tabs={auxTabs}
          overlay={isNarrow}
          title={auxTitle}
        >
          {auxContent}
        </RightAuxPane>
      </div>
    </div>
  );
}
