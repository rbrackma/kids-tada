import { useCallback, useEffect, useRef, useState } from 'react'
import { API, ChildSummary } from '../shared'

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

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} o`
  const mb = bytes / (1024 * 1024)
  if (mb < 1) return `${Math.round(bytes / 1024)} Ko`
  return `${mb.toFixed(1)} Mo`
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString('fr-FR', {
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

async function fetchExports(): Promise<ExportEntry[]> {
  const res = await fetch(`${API}/admin/offline-export`)
  if (!res.ok) throw new Error(`list failed: ${res.status}`)
  return res.json()
}

export default function OfflineExportSection({ children }: { children: ChildSummary[] }) {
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
  const [exports, setExports] = useState<ExportEntry[]>([])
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
    fetchExports().then(setExports).catch(() => {})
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
        throw new Error(body.detail || `Échec (${res.status})`)
      }
      const created: ExportEntry = await res.json()
      setJustCreated(created)
      refreshExports()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Échec de la génération')
    } finally {
      setGenerating(false)
    }
  }

  const remove = async (filename: string) => {
    if (!window.confirm(`Supprimer ${filename} ?`)) return
    await fetch(`${API}/admin/offline-export/${encodeURIComponent(filename)}`, { method: 'DELETE' })
    if (justCreated?.filename === filename) setJustCreated(null)
    refreshExports()
  }

  const overAvailable = estimate !== null && gifCount > estimate.gifs_available

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🌴 Pack hors ligne</h2>
      <p className="text-xs text-white/50 mb-3">
        Une page web autonome à emporter en vacances sans internet : les tâches des prochains
        jours et des GIFs de célébration, sans aucun identifiant ni mot de passe. Pas
        d'installation, pas de Docker — un simple fichier à ouvrir dans un navigateur.{' '}
        <a
          href="https://github.com/rbrackma/kids-tada/blob/main/docs/adr/0045-offline-kiosk-export.md"
          target="_blank" rel="noreferrer" className="underline hover:text-white/80"
        >
          Comment ça marche
        </a>
      </p>

      <div className="bg-white rounded-2xl px-4 py-4 shadow flex flex-col gap-4">
        <div className="flex flex-wrap gap-6">
          <label className="flex flex-col gap-1 text-sm text-gray-700">
            Combien de jours ?
            <input
              type="number" min={1} max={60} value={days}
              onChange={e => setDays(Math.max(1, Math.min(60, Number(e.target.value) || 1)))}
              className="w-24 px-3 py-2 rounded-lg border border-gray-300"
            />
          </label>
          <label className="flex flex-col gap-1 text-sm text-gray-700">
            Combien de GIFs ?
            <input
              type="number" min={0} max={300} value={gifCount}
              onChange={e => setGifCount(Math.max(0, Math.min(300, Number(e.target.value) || 0)))}
              className="w-24 px-3 py-2 rounded-lg border border-gray-300"
            />
            {estimate && (
              <span className="text-xs text-gray-400">
                {estimate.gifs_available} approuvé{estimate.gifs_available > 1 ? 's' : ''} au total
              </span>
            )}
          </label>
          <div className="flex flex-col gap-1 text-sm text-gray-700 justify-end">
            <span className="text-xs text-gray-500">Taille estimée</span>
            <span className="text-lg font-bold text-gray-900">
              {estimate ? `~${formatBytes(estimate.total_bytes)}` : '…'}
            </span>
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <span className="text-xs text-gray-500">Pour quels enfants ?</span>
          <div className="flex flex-wrap gap-2">
            {children.map(c => {
              const isOn = selected.has(c.id)
              return (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => toggleChild(c.id)}
                  aria-pressed={isOn}
                  className={`px-3 py-1.5 rounded-full text-sm font-semibold border transition-all ${
                    isOn
                      ? 'text-white border-transparent'
                      : 'bg-gray-50 text-gray-400 border-gray-200 hover:bg-gray-100'
                  }`}
                  style={isOn ? { backgroundColor: c.color } : undefined}
                >
                  {isOn ? '✓ ' : ''}{c.name}
                </button>
              )
            })}
          </div>
          {selectedIds.length === 0 && (
            <span className="text-xs text-red-600">Choisis au moins un enfant.</span>
          )}
        </div>

        {overAvailable && (
          <p className="text-xs text-amber-700 bg-amber-50 rounded-lg px-3 py-2">
            {estimate!.gifs_available === 0
              ? "Aucun GIF n'a encore été approuvé — le pack n'en contiendra pas."
              : `Seulement ${estimate!.gifs_available} GIF${estimate!.gifs_available > 1 ? 's ont' : ' a'} été `
                + `approuvé${estimate!.gifs_available > 1 ? 's' : ''} — le pack en contiendra moins que demandé.`}
          </p>
        )}

        <button
          disabled={generating}
          onClick={generate}
          className={`self-start px-5 py-2.5 rounded-xl font-bold transition-all ${
            generating ? 'bg-gray-100 text-gray-400' : 'bg-emerald-500 text-white hover:bg-emerald-600 active:scale-95'
          }`}
        >
          {generating ? 'Génération…' : '📦 Générer le pack'}
        </button>

        {error && <p className="text-sm text-red-600">⚠️ {error}</p>}

        {justCreated && (
          <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-3 text-sm text-emerald-900">
            <p className="font-semibold">Pack généré : {justCreated.filename} ({formatBytes(justCreated.size_bytes)})</p>
            <a
              href={downloadUrl(justCreated.filename)} download={justCreated.filename}
              className="inline-block mt-2 px-4 py-2 rounded-lg bg-emerald-500 text-white font-bold hover:bg-emerald-600"
            >
              ⬇️ Télécharger
            </a>
            <p className="mt-2 text-xs text-emerald-800">
              Une copie reste sur le NAS :{' '}
              <code className="font-mono bg-white/60 px-1 rounded">data/exports/{justCreated.filename}</code>.
              Décompresse-la où tu veux.
            </p>
          </div>
        )}

        {exports.length > 0 && (
          <div className="pt-3 border-t border-gray-100">
            <p className="text-xs font-semibold text-gray-500 mb-2">Packs déjà générés</p>
            <ul className="flex flex-col gap-2">
              {exports.map(e => (
                <li key={e.filename} className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-gray-700 truncate">
                    <span className="font-mono text-xs">{e.filename}</span>
                    {' '}<span className="text-gray-400">· {formatBytes(e.size_bytes)} · {formatDate(e.created_at)}</span>
                  </span>
                  <span className="shrink-0 flex gap-2">
                    <a
                      href={downloadUrl(e.filename)} download={e.filename}
                      className="text-xs px-2.5 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 hover:bg-emerald-100 font-semibold"
                    >
                      Télécharger
                    </a>
                    <button
                      onClick={() => remove(e.filename)}
                      className="text-xs px-2.5 py-1.5 rounded-lg bg-red-50 text-red-600 hover:bg-red-100 font-semibold"
                    >
                      Supprimer
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  )
}
