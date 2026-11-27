import { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronRight, Folder, HardDrive, Home, Loader2 } from 'lucide-react';
import { cn } from '../../lib/utils';
import type { FolderListing } from '../../types';
import { Button } from './Button';

/**
 * Lists the folders inside a folder on the daemon's machine. No path means
 * the home folder. Rejects when the folder is missing or cannot be read.
 */
export type FolderLister = (
  path?: string,
  opts?: { showHidden?: boolean },
) => Promise<FolderListing>;

export interface FolderBrowserProps {
  listFolders: FolderLister;
  /** Folder to open first. The home folder is opened when it cannot be listed. */
  initialPath?: string;
  /** Called with the absolute path of the folder on show. */
  onSelect: (path: string) => void;
  onCancel: () => void;
  className?: string;
}

function reasonFor(err: unknown): string {
  const message =
    err instanceof Error && err.message ? err.message : 'That folder could not be listed.';
  const hint = (err as { apiError?: { hint?: string } } | null)?.apiError?.hint;
  return hint ? `${message} ${hint}` : message;
}

/**
 * FolderBrowser picks a folder from listings the daemon supplies.
 *
 * A page in a browser cannot learn the absolute path of a folder the user
 * picks, so the dashboard served by the daemon cannot use the browser's own
 * picker. Clicking a folder opens it; "Use this folder" returns the folder on
 * show. Parents, crumbs and places come with each listing, so no path is
 * split or joined here.
 */
export function FolderBrowser({
  listFolders,
  initialPath,
  onSelect,
  onCancel,
  className,
}: FolderBrowserProps) {
  const [listing, setListing] = useState<FolderListing | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [showHidden, setShowHidden] = useState(false);

  // The newest request wins: a slow answer to an earlier click is dropped.
  const newest = useRef(0);
  // Kept in refs so a caller passing a new function or path on every render
  // does not restart the browser.
  const lister = useRef(listFolders);
  lister.current = listFolders;
  const startAt = useRef(initialPath);

  const open = useCallback(
    async (path: string | undefined, hidden: boolean, orHome = false) => {
      const request = ++newest.current;
      setLoading(true);
      try {
        let next: FolderListing;
        try {
          next = await lister.current(path, { showHidden: hidden });
        } catch (err) {
          if (!orHome || path === undefined) throw err;
          next = await lister.current(undefined, { showHidden: hidden });
        }
        if (request !== newest.current) return;
        setListing(next);
        setError(null);
      } catch (err) {
        if (request !== newest.current) return;
        setError(reasonFor(err));
      } finally {
        if (request === newest.current) setLoading(false);
      }
    },
    [],
  );

  useEffect(() => {
    // A half-typed starting path is not an error: open the home folder.
    void open(startAt.current?.trim() || undefined, false, true);
    return () => {
      newest.current += 1; // drop any answer that arrives after unmount
    };
  }, [open]);

  const toggleHidden = (hidden: boolean) => {
    setShowHidden(hidden);
    void open(listing?.path, hidden);
  };

  return (
    <div
      role="group"
      aria-label="Browse folders"
      className={cn('rounded-md border border-border bg-surface text-sm', className)}
    >
      {listing && (
        <div className="flex flex-wrap gap-1 border-b border-border px-2 py-1.5">
          {listing.places.map((place, i) => (
            <button
              key={place.path}
              type="button"
              onClick={() => void open(place.path, showHidden)}
              className="inline-flex items-center gap-1 rounded-full border border-border bg-surface-raised px-2 py-0.5 text-xs text-text-muted transition-colors hover:border-primary/50 hover:text-text"
            >
              {i === 0 ? <Home className="h-3 w-3" /> : <HardDrive className="h-3 w-3" />}
              {place.label}
            </button>
          ))}
        </div>
      )}

      {listing && (
        <nav
          aria-label="Folder path"
          className="flex flex-wrap items-center gap-x-0.5 gap-y-1 border-b border-border px-2.5 py-1.5 text-xs"
        >
          {listing.crumbs.map((crumb, i) => {
            const current = i === listing.crumbs.length - 1;
            return (
              <span key={crumb.path} className="inline-flex min-w-0 items-center gap-0.5">
                {i > 0 && <ChevronRight className="h-3 w-3 shrink-0 text-text-subtle" />}
                {current ? (
                  <span aria-current="location" className="truncate font-medium text-text">
                    {crumb.name}
                  </span>
                ) : (
                  <button
                    type="button"
                    data-path={crumb.path}
                    onClick={() => void open(crumb.path, showHidden)}
                    className="truncate rounded px-0.5 text-text-muted transition-colors hover:text-primary"
                  >
                    {crumb.name}
                  </button>
                )}
              </span>
            );
          })}
          {loading && <Loader2 className="ml-1 h-3 w-3 animate-spin text-text-subtle" />}
        </nav>
      )}

      {listing ? (
        <div aria-busy={loading} className={cn('max-h-48 overflow-y-auto', loading && 'opacity-60')}>
          {listing.entries.length === 0 ? (
            <p className="px-2.5 py-3 text-xs text-text-subtle">No folders here.</p>
          ) : (
            <ul>
              {listing.entries.map((entry) => (
                <li key={entry.path}>
                  <button
                    type="button"
                    onClick={() => void open(entry.path, showHidden)}
                    className="flex w-full items-center gap-2 px-2.5 py-1.5 text-left text-text transition-colors hover:bg-surface-raised"
                  >
                    <Folder className="h-4 w-4 shrink-0 text-text-subtle" />
                    <span className="min-w-0 flex-1 truncate">{entry.name}</span>
                    {entry.is_repo && (
                      <span className="shrink-0 rounded border border-border px-1 text-[10px] leading-4 text-text-subtle">
                        git
                      </span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          )}
          {listing.truncated && (
            <p className="border-t border-border px-2.5 py-1.5 text-xs text-text-subtle">
              Showing the first {listing.entries.length} folders. Type the path to reach the rest.
            </p>
          )}
        </div>
      ) : (
        loading && <p className="px-2.5 py-3 text-xs text-text-subtle">Listing folders…</p>
      )}

      {error && (
        <p role="alert" className="border-t border-border px-2.5 py-1.5 text-xs text-error">
          {error}
        </p>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-2.5 py-2">
        <label className="flex items-center gap-1.5 text-xs text-text-muted">
          <input
            type="checkbox"
            checked={showHidden}
            onChange={(e) => toggleHidden(e.target.checked)}
          />
          Show hidden folders
        </label>
        {/* ml-auto keeps the buttons on the right when the row wraps. */}
        <div className="ml-auto flex gap-2">
          <Button type="button" variant="outline" size="sm" onClick={onCancel}>
            Close
          </Button>
          <Button
            type="button"
            size="sm"
            disabled={!listing}
            onClick={() => listing && onSelect(listing.path)}
          >
            Use this folder
          </Button>
        </div>
      </div>
    </div>
  );
}
