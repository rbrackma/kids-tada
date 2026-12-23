import { ReactNode, useCallback, useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { DeleteButton, FoldedList, HistoryList, historyPage, type HistoryPage, Section } from '../ui'
import { formatBytes, sendDelete } from '../shared'
import { useT, type T } from '../i18n'

// Fichiers récents (ADR-0038).
//
// The storage container watches each child's folder on the NAS — the one a OneDrive sync engine
// keeps in step with their OneDrive — and lists what was added, changed or removed. This is a
// read-only view: nothing here can change a file, and the module itself cannot either.
//
// Like the homework and classify modules this calls the container directly. And like a module
// that is optional, it shows nothing at all when the container is not running.

const STORAGE_API = `${window.location.protocol}//${window.location.hostname}:8003`

type Kind = 'new' | 'updated' | 'removed'
type ChildStatus = {
  id: string
  name: string
  folder: string
  exists: boolean
  baselined: boolean
  truncated: boolean
  files: number
}
type Provider = { scan_seconds: number; children: ChildStatus[] }
type FileEvent = {
  id: number
  child_id: string
  path: string
  name: string
  folder: string
  kind: Kind
  size: number | null
  at: string
}
type ChildColor = { id: string; color: string }

const KIND_ICON: Record<Kind, string> = { new: '🆕', updated: '✏️', removed: '🗑️' }

async function fetchProvider(): Promise<Provider> {
  const res = await fetch(`${STORAGE_API}/admin/provider`)
  if (!res.ok) throw new Error(`provider ${res.status}`)
  return res.json()
}

// Midnight on this device, as an ISO time with its offset: the module compares in UTC.
function startOfToday(): string {
  const d = new Date()
  d.setHours(0, 0, 0, 0)
  return d.toISOString()
}

// Today's changes stay open; older ones are paged behind « Historique » (ADR-0053), continuing
// from the last one shown (its time and id).
async function fetchFiles(
  childId: string | null, part: 'today' | 'history', limit = 200, last: FileEvent | null = null,
): Promise<HistoryPage<FileEvent>> {
  const query = new URLSearchParams({ limit: String(limit) })
  if (part === 'today') query.set('since', startOfToday())
  else if (last) { query.set('before', last.at); query.set('before_id', String(last.id)) }
  else query.set('before', startOfToday())
  if (childId) query.set('child_id', childId)
  const res = await fetch(`${STORAGE_API}/admin/files?${query}`)
  if (!res.ok) throw new Error(`files ${res.status}`)
  return historyPage(res, await res.json())
}

function formatWhen(iso: string, t: T, locale: string): string {
  const then = new Date(iso)
  const now = new Date()
  const time = then.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })
  const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const days = Math.round((startOfDay(now) - startOfDay(then)) / 86_400_000)
  if (days === 0) return `${t('common.today')} ${time}`
  if (days === 1) return `${t('common.yesterday')} ${time}`
  return `${then.toLocaleDateString(locale, { day: 'numeric', month: 'short' })} ${time}`
}

export default function StorageManager({ children }: { children: ChildColor[] }) {
  const t = useT()
  const [provider, setProvider] = useState<Provider | null>(null)
  const [files, setFiles] = useState<FileEvent[]>([])
  const [reachable, setReachable] = useState<'checking' | 'ok' | 'down'>('checking')
  const [selected, setSelected] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const colors = Object.fromEntries(children.map(c => [c.id, c.color]))

  const reload = useCallback(() => {
    Promise.all([fetchProvider(), fetchFiles(selected, 'today')])
      .then(([p, f]) => { setProvider(p); setFiles(f.items); setReachable('ok') })
      .catch(() => setReachable('down'))
  }, [selected])

  useEffect(() => {
    reload()
    // The module scans on its own; this only keeps the list from going stale while Admin is open.
    const timer = window.setInterval(reload, 60_000)
    return () => window.clearInterval(timer)
  }, [reload])

  const scanNow = async () => {
    setBusy(true)
    try {
      await fetch(`${STORAGE_API}/admin/scan`, { method: 'POST' })
    } catch { /* the reload below shows whether the module is still there */ }
    reload()
    setBusy(false)
  }

  // Optional module: no card at all unless it is running.
  if (reachable !== 'ok' || !provider) return null

  const watched = provider.children.filter(c => c.exists)

  return (
    <Section icon="☁️" title={t('storage.title')} help={t('storage.help')}>
      <div className="flex flex-wrap gap-2 mb-3">
        {[{ id: null, name: t('storage.all'), exists: true, folder: '' }, ...provider.children].map(child => (
          <button
            key={child.id ?? ''} onClick={() => setSelected(child.id)} disabled={!child.exists} aria-pressed={selected === child.id}
            title={child.exists ? undefined : t('storage.folderMissing', { folder: child.folder })}
            className={`btn ${selected === child.id ? 'bg-white text-gray-900' : 'btn-glass'}`}
          >
            {child.id && <span aria-hidden="true" className="w-3 h-3 rounded-full" style={{ background: colors[child.id] ?? '#9ca3af' }} />}
            {child.name}
          </button>
        ))}
      </div>

      <div className="card flex flex-col gap-3">
        {watched.length === 0 && (
          <p className="text-sm">
            {t('storage.noFolder')}
            {provider.children[0] && ` ${t('storage.folderExample', { folder: provider.children[0].folder })}`}
          </p>
        )}
        {watched.filter(c => !c.baselined).map(c => <p key={c.id} className="text-sm">{t('storage.observing', { name: c.name })}</p>)}
        {watched.filter(c => c.truncated).map(c => <p key={c.id} className="text-sm text-amber-800">{t('storage.truncated', { name: c.name })}</p>)}

        {files.length === 0 ? <p className="text-sm">{t('storage.noChange')}</p> : (
          <ul className="flex flex-col divide-y divide-gray-200">
            {/* A sync can bring dozens of files in one day: the five latest open, the rest folded. */}
            <FoldedList as="li" items={files} visible={5} render={file => (
              <li key={file.id}>
                <FileRow file={file} colors={colors} remove={<DeleteButton onDelete={() => deleteFile(file).catch(() => {}).finally(reload)} />} />
              </li>
            )} />
          </ul>
        )}
        <button onClick={scanNow} disabled={busy} className="btn btn-soft">{busy ? t('storage.scanning') : `🔄 ${t('common.refresh')}`}</button>
      </div>

      {/* Emptying it forgets the lines only: no file is touched (ADR-0067). */}
      <HistoryList<FileEvent>
        label={t('storage.before')} help={t('storage.beforeHelp')}
        fetchPage={(_beforeId, limit, last) => fetchFiles(selected, 'history', limit, last)}
        getId={f => f.id}
        renderItem={(file, remove) => <div className="card !py-1"><FileRow file={file} colors={colors} remove={remove} /></div>}
        deleteOne={deleteFile}
        deleteAll={() => sendDelete(
          `/admin/files/history?before=${encodeURIComponent(startOfToday())}${selected ? `&child=${encodeURIComponent(selected)}` : ''}`, STORAGE_API,
        )}
        reloadKey={selected}
      />
    </Section>
  )
}

// The line only, not the file.
const deleteFile = (file: FileEvent) => sendDelete(`/admin/files/${file.id}`, STORAGE_API)

function FileRow({ file, colors, remove }: { file: FileEvent; colors: Record<string, string>; remove?: ReactNode }) {
  const t = useT()
  const locale = useLocale()
  return (
    <div className="py-2.5 flex items-start gap-2.5">
      <span role="img" aria-label={t(`storage.kind.${file.kind}`)} className="text-lg shrink-0">{KIND_ICON[file.kind]}</span>
      <div className="flex-1 min-w-0">
        <p className={`text-sm font-semibold break-words ${file.kind === 'removed' ? 'line-through text-gray-600' : ''}`}>{file.name}</p>
        <p className="text-xs text-gray-600">
          <span aria-hidden="true" className="inline-block w-2.5 h-2.5 rounded-full mr-1.5" style={{ background: colors[file.child_id] ?? '#9ca3af' }} />
          {[file.folder, file.size === null ? '' : formatBytes(file.size, t, locale), formatWhen(file.at, t, locale)].filter(Boolean).join(' · ')}
        </p>
      </div>
      {remove}
    </div>
  )
}
