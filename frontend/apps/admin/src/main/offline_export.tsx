import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { API, ChildSummary, formatBytes, sendDelete } from '../shared'
import { useT } from '../i18n'
import { DeleteButton, Field, HistoryList, historyPage, Note, Rich, Section, type HistoryPage } from '../ui'

// Offline kiosk export (ADR-0045): a self-contained zip a household takes on holiday, with
// no internet, no Docker, and no credentials of any kind in it — just that period's tasks
// (from whatever the real task provider says, today Google Tasks — ADR-0044) and a batch of
// celebration GIFs, embedded into one HTML page that runs by itself in any browser.
//
// This card only ever talks to /admin/offline-export. It never sees a Google credential —
// neither does the export itself; see backend/app/services/offline_export.py.

type SizeEstimate = {
  gifs_available: number; avg_gif_bytes: number; gif_bytes_total: number
  shell_bytes: number; total_bytes: number
}

type ExportEntry = {
  filename: string; size_bytes: number; created_at: string
  days: number; gif_count: number; child_ids: string[]
}

function formatDate(iso: string, locale: string): string {
  return new Date(iso).toLocaleString(locale, {
    day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
  })
}

// A plain link to the backend, not a fetch: the browser streams the file straight to disk
// instead of holding a multi-megabyte zip in JS memory.
const downloadUrl = (filename: string) =>
  `${API}/admin/offline-export/${encodeURIComponent(filename)}/download`

async function fetchEstimate(gifCount: number, childIds: string[]): Promise<SizeEstimate> {
  const params = new URLSearchParams({ gif_count: String(gifCount) })
  childIds.forEach(id => params.append('child_ids', id))
  const res = await fetch(`${API}/admin/offline-export/estimate?${params}`)
  if (!res.ok) throw new Error(`estimate failed: ${res.status}`)
  return res.json()
}

// The newest pack is on the page; the ones before it are a history like the others (ADR-0053).
async function fetchExports(scope: 'current' | 'history', limit = 1, last: ExportEntry | null = null): Promise<HistoryPage<ExportEntry>> {
  const params = new URLSearchParams({ scope, limit: String(limit) })
  if (last) params.set('before', last.filename)
  const res = await fetch(`${API}/admin/offline-export?${params}`)
  if (!res.ok) throw new Error(`list failed: ${res.status}`)
  return historyPage(res, await res.json())
}

const deletePack = (e: ExportEntry) => sendDelete(`/admin/offline-export/${encodeURIComponent(e.filename)}`)

function Pack({ pack, remove }: { pack: ExportEntry; remove: ReactNode }) {
  const t = useT()
  const locale = useLocale()
  return (
    <div className="card !py-3 flex flex-col gap-2">
      <p className="text-sm break-words">
        {pack.filename}
        <span className="block text-xs text-gray-600">{formatBytes(pack.size_bytes, t, locale)} · {formatDate(pack.created_at, locale)}</span>
      </p>
      <div className="flex gap-2">
        <a href={downloadUrl(pack.filename)} download={pack.filename} className="btn btn-soft flex-1">⬇️ {t('offline.download')}</a>
        {remove}
      </div>
    </div>
  )
}

export default function OfflineExportSection({ children }: { children: ChildSummary[] }) {
  const t = useT()
  const locale = useLocale()
  const [days, setDays] = useState(21)
  const [gifCount, setGifCount] = useState(20)
  // Everyone selected by default — deselecting is the exception, not the rule. `children` is
  // still empty on this component's first render (App.tsx fetches it after mount), so the
  // default selection is applied the first time it actually arrives, not at useState time.
  // After that one sync, later `children` updates (e.g. a background poll) never touch
  // `selected` again — that would silently undo a parent's own toggles.
  const [selected, setSelected] = useState<Set<string>>(() => new Set())
  const defaultedRef = useRef(false)
  useEffect(() => {
    if (!defaultedRef.current && children.length > 0) {
      setSelected(new Set(children.map(c => c.id)))
      defaultedRef.current = true
    }
  }, [children])
  const [estimate, setEstimate] = useState<SizeEstimate | null>(null)
  const [newest, setNewest] = useState<ExportEntry | null>(null)
  const [version, setVersion] = useState(0)
  const [generating, setGenerating] = useState(false)
  const [justCreated, setJustCreated] = useState<ExportEntry | null>(null)
  const [error, setError] = useState<string | null>(null)

  const toggleChild = (id: string) => {
    setSelected(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const refreshExports = useCallback(() => {
    fetchExports('current').then(page => setNewest(page.items[0] ?? null)).catch(() => {})
    setVersion(v => v + 1)
  }, [])

  useEffect(() => { refreshExports() }, [refreshExports])

  const selectedIds = children.filter(c => selected.has(c.id)).map(c => c.id)
  const selectedKey = selectedIds.join(',')

  // Debounced: the estimate call is cheap (local files only, no Google) but there is no
  // reason to fire one on every single keystroke while a number input is being typed into.
  useEffect(() => {
    if (selectedIds.length === 0) { setEstimate(null); return }
    const id = window.setTimeout(() => {
      fetchEstimate(gifCount, selectedIds).then(setEstimate).catch(() => setEstimate(null))
    }, 250)
    return () => window.clearTimeout(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- selectedKey stands in for selectedIds (a fresh array every render)
  }, [gifCount, selectedKey])

  const generate = async () => {
    if (selectedIds.length === 0) return
    setGenerating(true)
    setError(null)
    setJustCreated(null)
    try {
      const res = await fetch(`${API}/admin/offline-export`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ days, gif_count: gifCount, child_ids: selectedIds }),
      })
      if (!res.ok) {
        const body = await res.json().catch(() => ({}))
        throw new Error(body.detail || `${t('offline.failed')} (${res.status})`)
      }
      const created: ExportEntry = await res.json()
      setJustCreated(created)
      refreshExports()
    } catch (e) {
      setError(e instanceof Error ? e.message : t('offline.failed'))
    } finally {
      setGenerating(false)
    }
  }

  const removeNewest = (pack: ExportEntry) => {
    setError(null)
    deletePack(pack)
      .then(() => { if (justCreated?.filename === pack.filename) setJustCreated(null) })
      .catch(() => setError(t('history.deleteFailed')))
      .finally(refreshExports)
  }

  const overAvailable = estimate !== null && gifCount > estimate.gifs_available

  return (
    <Section icon="🌴" title={t('offline.title')}>
      <p className="mb-3 text-sm text-white/90">
        {t('offline.help')}{' '}
        <a
          href="https://github.com/rbrackma/kids-tada/blob/main/docs/adr/0045-offline-kiosk-export.md"
          target="_blank" rel="noreferrer" className="underline font-semibold"
        >
          {t('offline.how')}
        </a>
      </p>

      <div className="card flex flex-col gap-4">
        <div role="group" aria-label={t('offline.who')} className="flex flex-col gap-1.5">
          <span className="text-xs font-semibold text-gray-600">{t('offline.who')}</span>
          <div className="flex flex-wrap gap-2">
            {children.map(c => {
              const isOn = selected.has(c.id)
              return (
                <button
                  key={c.id} type="button" onClick={() => toggleChild(c.id)} aria-pressed={isOn}
                  className={`flex-1 min-w-fit px-4 rounded-xl border-2 text-sm font-semibold ${
                    isOn ? 'text-white border-transparent' : 'text-gray-800 border-gray-300'
                  }`}
                  style={isOn ? { backgroundColor: c.color } : undefined}
                >
                  {isOn ? '✓ ' : ''}{c.name}
                </button>
              )
            })}
          </div>
          {selectedIds.length === 0 && <Note>{t('offline.chooseChild')}</Note>}
        </div>

        <div className="grid grid-cols-2 gap-2 items-end">
          <Field label={t('offline.days')}>
            <input
              type="number" inputMode="numeric" min={1} max={60} value={days} className="field"
              onChange={e => setDays(Math.max(1, Math.min(60, Number(e.target.value) || 1)))}
            />
          </Field>
          <Field label={t('offline.gifs')}>
            <input
              type="number" inputMode="numeric" min={0} max={300} value={gifCount} className="field"
              onChange={e => setGifCount(Math.max(0, Math.min(300, Number(e.target.value) || 0)))}
            />
          </Field>
        </div>
        <p className="text-sm">
          {t('offline.size')} <b>{estimate ? `~${formatBytes(estimate.total_bytes, t, locale)}` : '…'}</b>
          {estimate && <span className="block text-xs text-gray-600">{t('offline.approved', { count: estimate.gifs_available })}</span>}
        </p>

        {overAvailable && (
          <p className="text-sm text-amber-900 bg-amber-50 rounded-xl px-3 py-2">
            {estimate!.gifs_available === 0
              ? t('offline.noGif')
              : t('offline.fewerGifs', { count: estimate!.gifs_available })}
          </p>
        )}

        {error && <Note>{error}</Note>}
        <button disabled={generating} onClick={generate} className="btn btn-main">
          {generating ? t('offline.generating') : `📦 ${t('offline.generate')}`}
        </button>

        {justCreated && (
          <div className="rounded-xl bg-green-50 border border-green-200 p-3 text-sm flex flex-col gap-2">
            <p className="font-semibold break-words">{t('offline.created', { file: justCreated.filename, size: formatBytes(justCreated.size_bytes, t, locale) })}</p>
            <a href={downloadUrl(justCreated.filename)} download={justCreated.filename} className="btn btn-good">⬇️ {t('offline.download')}</a>
            <p className="text-xs break-words">
              <Rich
                text={t('offline.copyOnNas')}
                nodes={{ path: <code className="font-mono">data/exports/{justCreated.filename}</code> }}
              />
            </p>
          </div>
        )}
      </div>

      {newest && (
        <div className="mt-4">
          <h3 className="mb-2 text-sm font-bold text-white">{t('offline.existing')}</h3>
          <Pack pack={newest} remove={<DeleteButton onDelete={() => removeNewest(newest)} />} />
          <HistoryList<ExportEntry>
            label={t('offline.older')} help={t('offline.olderHelp')} confirmAll={t('offline.confirmDeleteOlder')}
            fetchPage={(_beforeId, limit, last) => fetchExports('history', limit, last)}
            getId={e => e.filename}
            renderItem={(e, remove) => <Pack pack={e} remove={remove} />}
            deleteOne={deletePack}
            deleteAll={() => sendDelete('/admin/offline-export/history')}
            reloadKey={version}
          />
        </div>
      )}
    </Section>
  )
}
