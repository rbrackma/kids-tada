import { useCallback, useEffect, useState } from 'react'
import { FoldedList, HistoryList } from '../ui'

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

const KIND: Record<Kind, { icon: string; label: string }> = {
  new: { icon: '🆕', label: 'Nouveau' },
  updated: { icon: '✏️', label: 'Modifié' },
  removed: { icon: '🗑️', label: 'Supprimé' },
}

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
): Promise<FileEvent[]> {
  const query = new URLSearchParams({ limit: String(limit) })
  if (part === 'today') query.set('since', startOfToday())
  else if (last) { query.set('before', last.at); query.set('before_id', String(last.id)) }
  else query.set('before', startOfToday())
  if (childId) query.set('child_id', childId)
  const res = await fetch(`${STORAGE_API}/admin/files?${query}`)
  if (!res.ok) throw new Error(`files ${res.status}`)
  return res.json()
}

function formatSize(bytes: number | null): string {
  if (bytes === null) return ''
  if (bytes < 1024) return `${bytes} o`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} Ko`
  return `${(bytes / (1024 * 1024)).toFixed(1)} Mo`
}

function formatWhen(iso: string): string {
  const then = new Date(iso)
  const now = new Date()
  const time = then.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
  const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const days = Math.round((startOfDay(now) - startOfDay(then)) / 86_400_000)
  if (days === 0) return `aujourd'hui ${time}`
  if (days === 1) return `hier ${time}`
  return `${then.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })} ${time}`
}

export default function StorageManager({ children }: { children: ChildColor[] }) {
  const [provider, setProvider] = useState<Provider | null>(null)
  const [files, setFiles] = useState<FileEvent[]>([])
  const [reachable, setReachable] = useState<'checking' | 'ok' | 'down'>('checking')
  const [selected, setSelected] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const colors = Object.fromEntries(children.map(c => [c.id, c.color]))

  const reload = useCallback(() => {
    Promise.all([fetchProvider(), fetchFiles(selected, 'today')])
      .then(([p, f]) => { setProvider(p); setFiles(f); setReachable('ok') })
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
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">☁️ Fichiers récents</h2>
      <p className="text-xs text-white/50 mb-3">
        Fichiers ajoutés, modifiés ou supprimés dans le dossier de chaque enfant (celui que la
        synchronisation OneDrive garde à jour). Lecture seule : rien ici ne modifie un fichier.
      </p>

      <div className="bg-white rounded-2xl px-4 py-4 shadow flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setSelected(null)}
            className={`text-xs px-3 py-1.5 rounded-full border ${
              selected === null
                ? 'bg-blue-500 border-blue-500 text-white'
                : 'bg-white border-gray-200 text-gray-600 hover:border-blue-300'
            }`}
          >
            Tous
          </button>
          {provider.children.map(child => (
            <button
              key={child.id}
              onClick={() => setSelected(child.id)}
              disabled={!child.exists}
              title={child.exists ? undefined : `Dossier « ${child.folder} » introuvable`}
              className={`text-xs px-3 py-1.5 rounded-full border flex items-center gap-1.5 ${
                selected === child.id
                  ? 'bg-blue-500 border-blue-500 text-white'
                  : 'bg-white border-gray-200 text-gray-600 hover:border-blue-300'
              } ${child.exists ? '' : 'opacity-40 cursor-not-allowed'}`}
            >
              <span
                className="inline-block w-2 h-2 rounded-full"
                style={{ background: colors[child.id] ?? '#9ca3af' }}
              />
              {child.name}
            </button>
          ))}
          <button
            onClick={scanNow}
            disabled={busy}
            className="ml-auto text-xs px-3 py-1.5 rounded-lg bg-gray-100 text-gray-600 hover:bg-gray-200 font-semibold"
          >
            {busy ? 'Analyse…' : '🔄 Actualiser'}
          </button>
        </div>

        {watched.length === 0 && (
          <p className="text-xs text-gray-500">
            Aucun dossier d'enfant trouvé dans le partage. Il en faut un par enfant, nommé comme
            son prénom affiché sur le kiosque
            {provider.children[0] ? ` (par exemple « ${provider.children[0].folder} »)` : ''}.
          </p>
        )}
        {watched.filter(c => !c.baselined).map(c => (
          <p key={c.id} className="text-xs text-gray-500">
            {c.name} : dossier en cours d'observation — ce qui s'y trouve déjà n'est pas signalé
            comme nouveau.
          </p>
        ))}
        {watched.filter(c => c.truncated).map(c => (
          <p key={c.id} className="text-xs text-amber-600">
            {c.name} : le dossier contient trop de fichiers, seuls les premiers sont suivis.
          </p>
        ))}

        {files.length === 0 ? (
          <p className="text-sm text-gray-400 py-2">Aucun changement aujourd'hui.</p>
        ) : (
          <ul className="flex flex-col divide-y divide-gray-100">
            {/* A sync can bring dozens of files in one day: the five latest open, the rest folded. */}
            <FoldedList
              as="li" items={files} visible={5}
              render={file => <FileRow key={file.id} file={file} colors={colors} />}
            />
          </ul>
        )}
      </div>

      <HistoryList<FileEvent>
        label="🕘 Les jours d'avant"
        fetchPage={(_beforeId, limit, last) => fetchFiles(selected, 'history', limit, last)}
        getId={f => f.id}
        renderItem={file => (
          <ul className="bg-white rounded-xl px-3 shadow">
            <FileRow file={file} colors={colors} />
          </ul>
        )}
        reloadKey={selected}
      />
    </section>
  )
}

function FileRow({ file, colors }: { file: FileEvent; colors: Record<string, string> }) {
  const kind = KIND[file.kind]
  const dimmed = file.kind === 'removed'
  return (
    <li className="py-2 flex flex-col gap-1 text-sm sm:flex-row sm:items-center sm:gap-3">
      {/* On a phone the name gets a line to itself; the details sit below it. */}
      <div className="flex items-center gap-2 min-w-0 flex-1">
        <span title={kind.label} className="w-6 text-center shrink-0">{kind.icon}</span>
        <span
          className="inline-block w-2 h-2 rounded-full shrink-0"
          style={{ background: colors[file.child_id] ?? '#9ca3af' }}
        />
        <span
          title={file.path}
          className={`min-w-0 flex-1 truncate ${dimmed ? 'text-gray-400 line-through' : 'text-gray-800'}`}
        >
          {file.name}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 pl-8 text-xs text-gray-500 sm:flex-nowrap sm:pl-0 sm:shrink-0">
        {file.folder && (
          <span className="bg-gray-100 text-gray-600 rounded-full px-2 py-0.5 whitespace-nowrap">
            {file.folder}
          </span>
        )}
        <span className="text-gray-400 whitespace-nowrap sm:w-16 sm:text-right">
          {formatSize(file.size)}
        </span>
        <span className="whitespace-nowrap sm:w-32 sm:text-right">{formatWhen(file.at)}</span>
      </div>
    </li>
  )
}
