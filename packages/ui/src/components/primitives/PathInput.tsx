import * as React from 'react';
import { useState, useCallback, useEffect, useRef } from 'react';
import { cn } from '../../lib/utils';
import { FolderOpen, Loader2 } from 'lucide-react';
import type { NativeFolderPickOptions, NativeFolderPickResult } from '../../types';
import { FolderBrowser } from './FolderBrowser';
import type { FolderLister } from './FolderBrowser';

/**
 * Opens the host OS's native folder/file dialog (Finder on macOS, Explorer on
 * Windows, desktop dialog on Linux) via the local daemon.
 */
export type NativeFolderPicker = (
  opts?: NativeFolderPickOptions,
) => Promise<NativeFolderPickResult>;

/**
 * How the file/folder picker button behaves.
 *
 * - `'auto'`    — detect runtime: Tauri native dialog → daemon native OS
 *                 dialog (`pickFolder`: Finder / Explorer / desktop picker) →
 *                 headless inline folder browser (`listFolders`) → hidden.
 *                 The browser's own `showDirectoryPicker` is not used in auto
 *                 mode because browser sandboxes return only the folder name,
 *                 never its full path.
 * - `'browser'` — always use the browser File System Access API (shows
 *                 the "Allow this site…" permission prompt).
 * - `'none'`    — hide the picker button entirely. Best for remote / network
 *                 mode where the browser FS is irrelevant.
 * - `'custom'`  — show the button but delegate to `onBrowse` callback.
 *                 Use this for VS Code WebView (postMessage to extension
 *                 host) or server-side directory listing.
 */
export type PathPickerMode = 'auto' | 'browser' | 'none' | 'custom';

export interface PathInputProps {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  label?: string;
  hint?: string;
  disabled?: boolean;
  /** Whether to pick directories (true) or files (false). Default: true */
  directory?: boolean;
  /** Controls the file picker button behavior. Default: 'auto' */
  pickerMode?: PathPickerMode;
  /** Custom browse handler — required when pickerMode is 'custom'. */
  onBrowse?: () => void;
  /**
   * Opens the native OS folder/file dialog (Finder on macOS, Explorer on
   * Windows, desktop file dialog on Linux) through the local daemon and
   * returns the full filesystem path.
   */
  pickFolder?: NativeFolderPicker;
  /**
   * Fallback directory listing for headless or remote daemons where no local
   * GUI dialog can be opened (`supported: false`).
   */
  listFolders?: FolderLister;
  className?: string;
}

/** Detect whether we're running inside a Tauri webview. */
function isTauri(): boolean {
  return typeof window !== 'undefined' && '__TAURI__' in window;
}

/**
 * PathInput — a molecule combining a text input with a native OS folder/file
 * picker button and a subtle drag-and-drop zone.
 */
export function PathInput({
  value,
  onChange,
  placeholder = '/path/to/directory',
  label,
  hint,
  disabled = false,
  directory = true,
  pickerMode = 'auto',
  onBrowse,
  pickFolder,
  listFolders,
  className,
}: PathInputProps) {
  const [isDragOver, setIsDragOver] = useState(false);
  const [browsing, setBrowsing] = useState(false);
  const [picking, setPicking] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const pickAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      pickAbortRef.current?.abort();
    };
  }, []);

  // ── Resolve effective picker strategy ─────────────────────────
  const tauri = isTauri();
  const usesNativeDaemonPicker = pickerMode === 'auto' && !tauri && !!pickFolder;
  // The fallback inline browser lists folders only, so it cannot pick a file.
  const browsesDaemon = pickerMode === 'auto' && !tauri && directory && !!listFolders;
  const showPickerButton =
    pickerMode === 'browser' ||
    pickerMode === 'custom' ||
    (pickerMode === 'auto' && (tauri || usesNativeDaemonPicker || browsesDaemon));

  // ── Pick handler (environment-aware) ──────────────────────────
  const handlePickFolder = useCallback(async () => {
    // Custom handler takes priority
    if (pickerMode === 'custom') {
      onBrowse?.();
      return;
    }

    if (picking) return;

    // If the headless fallback browser is open, clicking Browse closes it.
    if (browsing) {
      setBrowsing(false);
      return;
    }

    // Tauri native dialog (falls through to daemon native picker only if the
    // Tauri dialog module is not allowlisted/compiled in).
    if (isTauri()) {
      try {
        const tauriDialog = '@tauri-apps/api/dialog';
        const { open } = await import(/* @vite-ignore */ tauriDialog);
        const selected = await open({ directory, multiple: false });
        if (typeof selected === 'string') onChange(selected);
        return;
      } catch {
        if (!pickFolder) return;
      }
    }

    // Native OS dialog (Finder / Explorer / Zenity / KDialog) via local daemon
    if (pickFolder && pickerMode === 'auto') {
      const controller = new AbortController();
      pickAbortRef.current = controller;
      setPicking(true);
      try {
        const result = await pickFolder({
          initialPath: value.trim() || undefined,
          directory,
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;
        if (result.supported) {
          if (!result.cancelled && result.path) {
            onChange(result.path);
          }
          return;
        }
        // Headless or remote daemon without a local GUI session — fall back.
        if (browsesDaemon) {
          setBrowsing(true);
        }
      } catch {
        if (!controller.signal.aborted && browsesDaemon) {
          setBrowsing(true);
        }
      } finally {
        if (pickAbortRef.current === controller) {
          pickAbortRef.current = null;
          setPicking(false);
        }
      }
      return;
    }

    // Fallback folder browser fed by the daemon (headless / stories)
    if (browsesDaemon) {
      setBrowsing((open) => !open);
      return;
    }

    // Browser File System Access API
    // NOTE: This only returns the folder/file NAME, not the full path.
    // Only reached when pickerMode is explicitly 'browser'.
    try {
      if ('showDirectoryPicker' in window && directory) {
        const handle = await (window as any).showDirectoryPicker({ mode: 'read' });
        onChange(handle.name);
      } else if ('showOpenFilePicker' in window && !directory) {
        const [handle] = await (window as any).showOpenFilePicker({ mode: 'read' });
        onChange(handle.name);
      }
    } catch {
      // User cancelled — ignore
    }
  }, [
    directory,
    onChange,
    pickerMode,
    onBrowse,
    pickFolder,
    browsesDaemon,
    browsing,
    picking,
    value,
  ]);

  // ── Drag & drop ──────────────────────────────────────────────
  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (!disabled) setIsDragOver(true);
  }, [disabled]);

  const handleDragLeave = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
  }, []);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
    if (disabled) return;

    // Try to get the path from the dropped items
    const items = e.dataTransfer.items;
    if (items?.length) {
      const item = items[0];
      // webkitGetAsEntry gives us the full relative path in some browsers
      const entry = (item as any).webkitGetAsEntry?.();
      if (entry) {
        onChange(entry.fullPath?.replace(/^\//, '') || entry.name);
        return;
      }
    }

    // Fallback: use file list
    const files = e.dataTransfer.files;
    if (files?.length) {
      // For directories dragged from Finder, the path comes through as the name
      const file = files[0];
      // webkitRelativePath or name
      onChange((file as any).path || file.name);
    }
  }, [disabled, onChange]);

  return (
    <div className={cn('space-y-1.5', className)}>
      {label && (
        <label className="block text-sm font-medium text-text-muted">
          {label}
        </label>
      )}
      <div
        className={cn(
          'relative flex items-center rounded-md border transition-all',
          isDragOver
            ? 'border-primary bg-primary-muted/10 ring-2 ring-primary/30'
            : 'border-border bg-surface-raised',
          disabled && 'opacity-50 cursor-not-allowed',
        )}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        <input
          ref={inputRef}
          type="text"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          disabled={disabled}
          className={cn(
            'flex-1 bg-transparent px-3 py-2 text-sm text-text placeholder:text-text-subtle',
            'focus:outline-none',
            'min-w-0',
          )}
        />
        {showPickerButton && (
          <button
            type="button"
            onClick={handlePickFolder}
            disabled={disabled || picking}
            title={directory ? 'Browse for folder' : 'Browse for file'}
            aria-label={directory ? 'Browse for folder' : 'Browse for file'}
            aria-busy={picking || undefined}
            aria-expanded={!usesNativeDaemonPicker && browsesDaemon ? browsing : undefined}
            className={cn(
              'flex-shrink-0 flex items-center justify-center px-2.5 py-2',
              'text-text-muted hover:text-primary transition-colors',
              'border-l border-border',
              (disabled || picking) && 'pointer-events-none',
            )}
          >
            {picking ? (
              <Loader2 className="w-4 h-4 animate-spin text-primary" />
            ) : (
              <FolderOpen className="w-4 h-4" />
            )}
          </button>
        )}
      </div>
      {browsing && browsesDaemon && listFolders && (
        <FolderBrowser
          listFolders={listFolders}
          initialPath={value}
          onSelect={(picked) => {
            onChange(picked);
            setBrowsing(false);
          }}
          onCancel={() => setBrowsing(false)}
        />
      )}
      {hint && (
        <p className="text-xs text-text-subtle">{hint}</p>
      )}
      {isDragOver && (
        <p className="text-xs text-primary font-medium animate-pulse">
          Drop to set path
        </p>
      )}
    </div>
  );
}
