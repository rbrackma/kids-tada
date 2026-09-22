import React, { useEffect, useState } from 'react'
import { API, ChildSummary } from '../shared'

// Celebration GIFs: the Giphy search words and the parent's keep-or-discard review.

// ─── Celebration GIFs — daily download + parent review (keep/discard) ─────────
//
// Two independent review queues, both gated behind an explicit "load" click
// since GIFs are heavy: GifPendingReview is the first pass on freshly
// downloaded candidates, GifKeptReview lets a parent re-open already-approved
// GIFs at any time to free room under GIPHY_MAX_KEPT_ON_DISK. A decided GIF is
// removed from whichever list it came from immediately (client-side filter),
// so the dashboard never accumulates already-handled items.

export type GifCandidate = { id: number; childId: string; title: string; keyword: string }
export type ApprovedGif = { id: number; childId: string; title: string; keyword: string; url: string }
export type GifStats = {
  pendingCount: number; approvedCount: number; giphyMaxKeptOnDisk: number
  dailyDownloadHour: number; timezone: string
}

// GET /gifs/pending, /gifs/approved, /gifs/stats response shapes (see backend/app/schemas/__init__.py)
export type BackendGifCandidate = { id: number; child_id: string; title: string; keyword: string; downloaded_at: string }
export type BackendApprovedGif = { id: number; child_id: string; title: string; keyword: string; url: string }
export type BackendGifStats = {
  pending_count: number; approved_count: number; giphy_max_kept_on_disk: number
  daily_download_hour: number; timezone: string
}

export async function fetchGifStats(): Promise<GifStats> {
  const res = await fetch(`${API}/gifs/stats`)
  if (!res.ok) throw new Error(`GET gifs/stats failed: ${res.status}`)
  const d: BackendGifStats = await res.json()
  return {
    pendingCount: d.pending_count, approvedCount: d.approved_count, giphyMaxKeptOnDisk: d.giphy_max_kept_on_disk,
    dailyDownloadHour: d.daily_download_hour, timezone: d.timezone,
  }
}

export async function fetchPendingGifs(): Promise<GifCandidate[]> {
  const res = await fetch(`${API}/gifs/pending`)
  if (!res.ok) throw new Error(`GET gifs/pending failed: ${res.status}`)
  const d: BackendGifCandidate[] = await res.json()
  return d.map(g => ({ id: g.id, childId: g.child_id, title: g.title, keyword: g.keyword }))
}

export async function fetchApprovedGifs(): Promise<ApprovedGif[]> {
  const res = await fetch(`${API}/gifs/approved`)
  if (!res.ok) throw new Error(`GET gifs/approved failed: ${res.status}`)
  const d: BackendApprovedGif[] = await res.json()
  return d.map(g => ({ id: g.id, childId: g.child_id, title: g.title, keyword: g.keyword, url: g.url }))
}

export function decideGif(id: number, decision: 'keep' | 'discard'): Promise<Response> {
  return fetch(`${API}/gifs/${id}/decide`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ decision }),
  })
}

// POST /children/{id}/gifs/download response shape (see backend/app/schemas/__init__.py) —
// a small on-demand batch (backend's MANUAL_DOWNLOAD_QUOTA) so a parent can test the
// pipeline right after setting a child's keywords, instead of waiting for the nightly job.
export type BackendGifDownloadResult = { child_id: string; downloaded: number }

export async function triggerGifDownload(childId: string): Promise<BackendGifDownloadResult> {
  const res = await fetch(`${API}/children/${childId}/gifs/download`, { method: 'POST' })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.detail ?? `POST gifs/download failed: ${res.status}`)
  }
  return res.json()
}

export function GifCard({ gif, children, imgSrc, actions }: {
  gif: { childId: string; title: string }
  children: ChildSummary[]
  imgSrc: string
  actions: React.ReactNode
}) {
  const child = children.find(c => c.id === gif.childId)
  return (
    <div className="bg-white rounded-2xl p-3 shadow flex flex-col gap-2">
      <img src={imgSrc} alt={gif.title} className="w-full h-32 object-contain rounded-xl bg-gray-50" />
      <span className="text-xs font-semibold truncate" style={{ color: child?.color }}>
        {child?.name ?? gif.childId}
      </span>
      <div className="flex gap-2">{actions}</div>
    </div>
  )
}

export function GifDownloadButton({ child, onDownloaded }: {
  child: ChildSummary
  onDownloaded: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  const download = () => {
    setBusy(true)
    setMessage('')
    triggerGifDownload(child.id)
      .then(result => {
        setMessage(result.downloaded > 0 ? `✅ ${result.downloaded} nouveau(x)` : 'Aucun nouveau GIF trouvé')
        onDownloaded()
      })
      .catch(err => setMessage(`❌ ${err instanceof Error ? err.message : 'Échec'}`))
      .finally(() => setBusy(false))
  }

  return (
    <div className="flex items-center gap-2 bg-white rounded-2xl px-3 py-2 shadow">
      <span className="text-xs font-semibold shrink-0" style={{ color: child.color }}>{child.name}</span>
      <button
        onClick={download}
        disabled={busy}
        className="shrink-0 text-xs px-3 py-1.5 rounded-lg bg-purple-500 text-white hover:bg-purple-600 active:scale-95 transition-all font-semibold disabled:opacity-50"
      >
        {busy ? '⏳ Téléchargement…' : '📥 Télécharger maintenant'}
      </button>
      {message && <span className="text-xs text-gray-400 truncate">{message}</span>}
    </div>
  )
}

export function GifPendingReview({ children, pendingCount, dailyDownloadHour, timezone, onDecided }: {
  children: ChildSummary[]
  pendingCount: number
  dailyDownloadHour: number
  timezone: string
  onDecided: () => void
}) {
  const [loaded, setLoaded] = useState(false)
  const [gifs, setGifs] = useState<GifCandidate[]>([])

  const load = () => { fetchPendingGifs().then(g => { setGifs(g); setLoaded(true) }).catch(() => {}) }

  const decide = (id: number, decision: 'keep' | 'discard') => {
    decideGif(id, decision)
      .then(() => { setGifs(prev => prev.filter(g => g.id !== id)); onDecided() })
      .catch(() => {})
  }

  // A manual download adds pending GIFs behind the scenes — refresh the list too,
  // but only if it's already been loaded (no point loading it just for this).
  const handleDownloaded = () => {
    onDecided()
    if (loaded) load()
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">
        🎬 GIFs à valider{' '}
        {pendingCount > 0 && (
          <span className="ml-1 bg-orange-400 text-white text-xs font-bold px-2 py-0.5 rounded-full">
            {pendingCount}
          </span>
        )}
      </h2>
      <p className="text-xs text-white/50 mb-3">
        De nouveaux GIFs sont téléchargés automatiquement chaque jour à{' '}
        {String(dailyDownloadHour).padStart(2, '0')}:00 ({timezone}), ou tout de suite avec le bouton ci-dessous.
      </p>
      <div className="flex flex-wrap gap-2 mb-4">
        {children.map(child => (
          <GifDownloadButton key={child.id} child={child} onDownloaded={handleDownloaded} />
        ))}
      </div>
      {!loaded ? (
        <button
          onClick={load}
          className="px-4 py-2 bg-purple-500 text-white rounded-xl text-sm font-semibold hover:bg-purple-600 active:scale-95 transition-all"
        >
          📥 Charger les GIFs à valider
        </button>
      ) : gifs.length === 0 ? (
        <p className="text-white/50 text-sm">Aucun GIF en attente de validation.</p>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
          {gifs.map(g => (
            <GifCard
              key={g.id}
              gif={g}
              children={children}
              imgSrc={`${API}/gifs/pending/${g.id}/file`}
              actions={<>
                <button
                  onClick={() => decide(g.id, 'keep')}
                  className="flex-1 py-1.5 rounded-lg bg-green-500 text-white text-xs font-semibold hover:bg-green-600 active:scale-95 transition-all"
                >
                  ✅ Garder
                </button>
                <button
                  onClick={() => decide(g.id, 'discard')}
                  className="flex-1 py-1.5 rounded-lg bg-red-400 text-white text-xs font-semibold hover:bg-red-500 active:scale-95 transition-all"
                >
                  ❌ Ignorer
                </button>
              </>}
            />
          ))}
        </div>
      )}
    </section>
  )
}

export function GifKeptReview({ children, approvedCount, giphyMaxKeptOnDisk, onDecided }: {
  children: ChildSummary[]
  approvedCount: number
  giphyMaxKeptOnDisk: number
  onDecided: () => void
}) {
  const [loaded, setLoaded] = useState(false)
  const [gifs, setGifs] = useState<ApprovedGif[]>([])

  const load = () => { fetchApprovedGifs().then(g => { setGifs(g); setLoaded(true) }).catch(() => {}) }

  const retire = (id: number) => {
    decideGif(id, 'discard')
      .then(() => { setGifs(prev => prev.filter(g => g.id !== id)); onDecided() })
      .catch(() => {})
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">
        🗂️ GIFs gardés{' '}
        <span className="ml-1 text-xs font-normal text-white/50">
          ({approvedCount} / {giphyMaxKeptOnDisk})
        </span>
      </h2>
      <p className="text-xs text-white/50 mb-3">
        Retire un GIF déjà gardé pour libérer de la place — utile si la limite sur disque est atteinte.
      </p>
      {!loaded ? (
        <button
          onClick={load}
          className="px-4 py-2 bg-purple-500 text-white rounded-xl text-sm font-semibold hover:bg-purple-600 active:scale-95 transition-all"
        >
          🗂️ Charger les GIFs gardés
        </button>
      ) : gifs.length === 0 ? (
        <p className="text-white/50 text-sm">Aucun GIF gardé pour l'instant.</p>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
          {gifs.map(g => (
            <GifCard
              key={g.id}
              gif={g}
              children={children}
              imgSrc={`${API}${g.url}`}
              actions={
                <button
                  onClick={() => retire(g.id)}
                  className="flex-1 py-1.5 rounded-lg bg-red-400 text-white text-xs font-semibold hover:bg-red-500 active:scale-95 transition-all"
                >
                  ❌ Retirer
                </button>
              }
            />
          ))}
        </div>
      )}
    </section>
  )
}

// ─── Giphy keywords — per-child, admin-editable (survives a container restart,
// unlike .env which is bind-mounted read-only into the backend — see
// backend/app/services/child_settings.py) ──────────────────────────────────

export type GiphyKeywords = { childId: string; keywords: string[]; isOverride: boolean }

// GET/PUT/DELETE /children/{id}/giphy-keywords response shape (see backend/app/schemas/__init__.py)
export type BackendGiphyKeywords = { child_id: string; keywords: string[]; is_override: boolean }

export function fromBackendGiphyKeywords(d: BackendGiphyKeywords): GiphyKeywords {
  return { childId: d.child_id, keywords: d.keywords, isOverride: d.is_override }
}

export async function fetchGiphyKeywords(childId: string): Promise<GiphyKeywords> {
  const res = await fetch(`${API}/children/${childId}/giphy-keywords`)
  if (!res.ok) throw new Error(`GET giphy-keywords failed: ${res.status}`)
  return fromBackendGiphyKeywords(await res.json())
}

export function saveGiphyKeywords(childId: string, keywords: string[]): Promise<Response> {
  return fetch(`${API}/children/${childId}/giphy-keywords`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ keywords }),
  })
}

export function resetGiphyKeywords(childId: string): Promise<Response> {
  return fetch(`${API}/children/${childId}/giphy-keywords`, { method: 'DELETE' })
}

export function GiphyKeywordsRow({ child, data, onSave, onReset }: {
  child: ChildSummary
  data: GiphyKeywords | undefined
  onSave: (childId: string, text: string) => void
  onReset: (childId: string) => void
}) {
  const [text, setText] = useState('')

  // data arrives async after the initial per-child fetch — sync the input once
  // it's known, and again whenever a save/reset changes it server-side.
  useEffect(() => {
    if (data) setText(data.keywords.join(' '))
  }, [data])

  if (!data) return null

  return (
    <div className="flex items-center gap-3 bg-white rounded-2xl px-4 py-3 shadow">
      <span
        className="text-sm font-semibold w-20 shrink-0 truncate"
        style={{ color: child.color }}
      >
        {child.name}
      </span>
      <input
        type="text"
        className="flex-1 border rounded-lg px-3 py-2 text-sm"
        placeholder="mots-clés séparés par des espaces"
        value={text}
        onChange={e => setText(e.target.value)}
        onKeyDown={e => e.key === 'Enter' && onSave(child.id, text)}
      />
      <button
        onClick={() => onSave(child.id, text)}
        className="shrink-0 text-xs px-3 py-2 rounded-lg bg-blue-500 text-white hover:bg-blue-600 font-semibold transition-colors"
      >
        💾 Sauver
      </button>
      {data.isOverride && (
        <button
          onClick={() => onReset(child.id)}
          className="shrink-0 text-xs px-3 py-2 rounded-lg bg-gray-100 text-gray-600 hover:bg-gray-200 font-semibold transition-colors"
          title="Revenir aux mots-clés définis dans .env"
        >
          ↺ Défaut
        </button>
      )}
    </div>
  )
}

export function GiphyKeywordsManager({ children, keywordsByChild, onSave, onReset }: {
  children: ChildSummary[]
  keywordsByChild: Record<string, GiphyKeywords>
  onSave: (childId: string, text: string) => void
  onReset: (childId: string) => void
}) {
  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🔎 Mots-clés Giphy</h2>
      <p className="text-xs text-white/50 mb-3">
        Mots-clés utilisés pour chercher les GIFs de célébration de chaque enfant.
        Une modification ici est enregistrée en base de données et survit à un
        redémarrage du serveur — contrairement à .env, qui n'est relu qu'au démarrage.
      </p>
      <div className="flex flex-col gap-2">
        {children.map(child => (
          <GiphyKeywordsRow
            key={child.id}
            child={child}
            data={keywordsByChild[child.id]}
            onSave={onSave}
            onReset={onReset}
          />
        ))}
      </div>
    </section>
  )
}
