import { useState, useEffect, useCallback, useRef } from 'react'
import { Download, RefreshCw, X, ExternalLink } from 'lucide-react'
import { Button, type WorkspaceBanner } from '@prep/ui'

type UpdateStatus = 'idle' | 'available' | 'downloading' | 'ready' | 'error'

interface UpdateManifest {
  version: string
  date?: string
  body?: string
}

interface UpdateBannerProps {
  checkIntervalMs?: number
}

// Detect if running inside Tauri
const isTauri = typeof window !== 'undefined' && !!(window as any).__TAURI__

function resolveReleaseUrl(manifest: UpdateManifest | null): string {
  const fromBody = manifest?.body?.match(/https?:\/\/[^\s)]+/)?.[0]
  if (fromBody) return fromBody
  if (manifest?.version) {
    return `https://github.com/MagneticAnomaly/SourcePrep/releases/tag/app-v${manifest.version}`
  }
  return 'https://github.com/MagneticAnomaly/SourcePrep/releases'
}

async function openExternalUrl(url: string): Promise<void> {
  if (isTauri) {
    try {
      const { open } = await import('@tauri-apps/api/shell')
      await open(url)
      return
    } catch {
      // Fallback to browser window.open if shell plugin unavailable
    }
  }
  window.open(url, '_blank', 'noopener,noreferrer')
}

export function useUpdateBanner(checkIntervalMs = 30 * 60 * 1000): WorkspaceBanner | null {
  const [status, setStatus] = useState<UpdateStatus>('idle')
  const [manifest, setManifest] = useState<UpdateManifest | null>(null)
  const [dismissed, setDismissed] = useState(false)
  const [downloadProgress, setDownloadProgress] = useState(0)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const unlistenRef = useRef<(() => void) | null>(null)

  const checkForUpdate = useCallback(async () => {
    if (!isTauri) return
    try {
      const { checkUpdate } = await import('@tauri-apps/api/updater')
      const { shouldUpdate, manifest: m } = await checkUpdate()
      if (shouldUpdate && m) {
        setManifest({ version: m.version, date: m.date, body: m.body })
        setStatus('available')
        setDismissed(false)
      }
    } catch (e) {
      console.debug('[Updater] Check failed:', e)
    }
  }, [])

  useEffect(() => {
    if (!isTauri) return
    const initialTimeout = setTimeout(checkForUpdate, 5000)
    const interval = setInterval(checkForUpdate, checkIntervalMs)
    return () => {
      clearTimeout(initialTimeout)
      clearInterval(interval)
    }
  }, [checkForUpdate, checkIntervalMs])

  useEffect(() => {
    return () => {
      if (unlistenRef.current) {
        unlistenRef.current()
        unlistenRef.current = null
      }
    }
  }, [])

  const handleInstall = useCallback(async () => {
    if (!isTauri) return
    setStatus('downloading')
    setDownloadProgress(0)
    try {
      const { installUpdate, onUpdaterEvent } = await import('@tauri-apps/api/updater')
      const { relaunch } = await import('@tauri-apps/api/process')
      const unlisten = await onUpdaterEvent(({ error, status: eventStatus }) => {
        if (error) {
          setStatus('error')
          setErrorMsg(String(error))
          return
        }
        switch (eventStatus) {
          case 'PENDING':
            setDownloadProgress((prev) => Math.min(prev + 10, 90))
            break
          case 'DONE':
            setDownloadProgress(100)
            setStatus('ready')
            break
          case 'ERROR':
            setStatus('error')
            setErrorMsg('Update installation failed')
            break
        }
      })
      unlistenRef.current = unlisten
      await installUpdate()
      await relaunch()
    } catch (e: unknown) {
      setStatus('error')
      setErrorMsg(e instanceof Error ? e.message : 'Failed to install update')
    }
  }, [])

  if (!isTauri || status === 'idle' || dismissed) return null

  if (status === 'error') {
    return {
      id: 'app-update-error',
      kind: 'update',
      severity: 'warning',
      message: `Update failed: ${errorMsg || 'Unknown error'}`,
      actionLabel: 'Retry',
      onAction: () => {
        setStatus('available')
        setErrorMsg(null)
      },
      dismissible: true,
      onDismiss: () => {
        setDismissed(true)
        setStatus('idle')
      },
    }
  }

  if (status === 'downloading' || status === 'ready') {
    return {
      id: 'app-update-progress',
      kind: 'update',
      severity: 'info',
      message:
        status === 'ready'
          ? 'Update installed. Restarting…'
          : `Downloading SourcePrep update (${downloadProgress}%)…`,
    }
  }

  return {
    id: 'app-update-available',
    kind: 'update',
    severity: 'info',
    message: `SourcePrep v${manifest?.version ?? ''} is available.`,
    actionLabel: 'Update & Restart',
    onAction: () => {
      void handleInstall()
    },
    dismissible: true,
    onDismiss: () => setDismissed(true),
  }
}

export function UpdateBanner({ checkIntervalMs = 30 * 60 * 1000 }: UpdateBannerProps) {
  const [status, setStatus] = useState<UpdateStatus>('idle')
  const [manifest, setManifest] = useState<UpdateManifest | null>(null)
  const [dismissed, setDismissed] = useState(false)
  const [downloadProgress, setDownloadProgress] = useState(0)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const unlistenRef = useRef<(() => void) | null>(null)

  const checkForUpdate = useCallback(async () => {
    if (!isTauri) return

    try {
      const { checkUpdate } = await import('@tauri-apps/api/updater')
      const { shouldUpdate, manifest: m } = await checkUpdate()

      if (shouldUpdate && m) {
        setManifest({ version: m.version, date: m.date, body: m.body })
        setStatus('available')
        setDismissed(false)
      }
    } catch (e) {
      console.debug('[Updater] Check failed:', e)
    }
  }, [])

  useEffect(() => {
    if (!isTauri) return
    const initialTimeout = setTimeout(checkForUpdate, 5000)
    const interval = setInterval(checkForUpdate, checkIntervalMs)
    return () => {
      clearTimeout(initialTimeout)
      clearInterval(interval)
    }
  }, [checkForUpdate, checkIntervalMs])

  useEffect(() => {
    return () => {
      if (unlistenRef.current) {
        unlistenRef.current()
        unlistenRef.current = null
      }
    }
  }, [])

  const handleInstall = async () => {
    if (!isTauri) return
    setStatus('downloading')
    setDownloadProgress(0)
    try {
      const { installUpdate, onUpdaterEvent } = await import('@tauri-apps/api/updater')
      const { relaunch } = await import('@tauri-apps/api/process')
      const unlisten = await onUpdaterEvent(({ error, status: eventStatus }) => {
        if (error) {
          setStatus('error')
          setErrorMsg(String(error))
          return
        }
        switch (eventStatus) {
          case 'PENDING':
            setDownloadProgress((prev) => Math.min(prev + 10, 90))
            break
          case 'DONE':
            setDownloadProgress(100)
            setStatus('ready')
            break
          case 'ERROR':
            setStatus('error')
            setErrorMsg('Update installation failed')
            break
        }
      })
      unlistenRef.current = unlisten
      await installUpdate()
      await relaunch()
    } catch (e: unknown) {
      setStatus('error')
      setErrorMsg(e instanceof Error ? e.message : 'Failed to install update')
    }
  }

  if (!isTauri || status === 'idle' || dismissed) {
    return null
  }

  if (status === 'error') {
    return (
      <div className="w-full border-b border-warning/30 bg-warning/15 text-text px-4 py-2 text-xs font-medium flex items-center justify-center gap-3">
        <RefreshCw className="w-4 h-4 shrink-0 text-warning" />
        <span>Update failed: {errorMsg || 'Unknown error'}</span>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            setStatus('available')
            setErrorMsg(null)
          }}
        >
          Retry
        </Button>
        <button
          type="button"
          onClick={() => {
            setDismissed(true)
            setStatus('idle')
          }}
          className="ml-2 opacity-70 hover:opacity-100 transition-opacity"
          aria-label="Dismiss"
        >
          <X className="w-4 h-4" />
        </button>
      </div>
    )
  }

  if (status === 'downloading' || status === 'ready') {
    return (
      <div className="w-full border-b border-primary/30 bg-primary text-primary-foreground px-4 py-2 text-xs font-medium">
        <div className="flex items-center justify-center gap-3">
          <Download className="w-4 h-4 shrink-0 motion-safe:animate-pulse" />
          <span>{status === 'ready' ? 'Update installed. Restarting…' : 'Downloading update…'}</span>
        </div>
        <div className="mt-1 max-w-md mx-auto">
          <div className="h-1 bg-primary-foreground/20 rounded-full overflow-hidden">
            <div
              className="h-full bg-primary-foreground rounded-full transition-all duration-300"
              style={{ width: `${downloadProgress}%` }}
            />
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="w-full border-b border-primary/30 bg-primary text-primary-foreground px-4 py-2 text-xs font-medium flex items-center justify-center gap-3">
      <Download className="w-4 h-4 shrink-0" />
      <span>
        SourcePrep <strong>v{manifest?.version}</strong> is available.
      </span>
      {manifest && (
        <button
          type="button"
          onClick={() => void openExternalUrl(resolveReleaseUrl(manifest))}
          className="underline underline-offset-2 opacity-85 hover:opacity-100 flex items-center gap-1"
        >
          <ExternalLink className="w-3 h-3" />
          What&apos;s new
        </button>
      )}
      <Button variant="secondary" size="sm" onClick={handleInstall} icon={Download}>
        Update &amp; Restart
      </Button>
      <button
        type="button"
        onClick={() => setDismissed(true)}
        className="ml-2 opacity-70 hover:opacity-100 transition-opacity"
        aria-label="Dismiss"
      >
        <X className="w-4 h-4" />
      </button>
    </div>
  )
}
