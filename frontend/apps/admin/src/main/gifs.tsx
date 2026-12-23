import React, { useEffect, useState } from 'react'
import { API, ChildSummary } from '../shared'
import { Field, Note, Rich, RowFold, Section } from '../ui'
import { SecretHelp } from '../SecretHelp'
import { useT } from '../i18n'

// Celebration GIFs: the Giphy search words and the parent's keep-or-discard review.

// ─── Celebration GIFs — daily download + parent review (keep/discard) ─────────
//
// Two independent review queues, both gated behind an explicit "load" click
// since GIFs are heavy: GifPendingReview is the first pass on freshly
// downloaded candidates, GifKeptReview lets a parent re-open already-approved
// GIFs at any time to free room under the limit set here. A decided GIF is
// removed from whichever list it came from immediately (client-side filter),
// so the dashboard never accumulates already-handled items.

export type GifCandidate = { id: number; childId: string; title: string; keyword: string }
export type ApprovedGif = { id: number; childId: string; title: string; keyword: string; url: string }
// All Admin ever learns about the Giphy key: the backend never sends it back (ADR-0068).
export type GiphyState = 'not_set' | 'ok' | 'paused' | 'refused'
export type GifStats = {
  pendingCount: number; approvedCount: number; giphyMaxKeptOnDisk: number
  dailyDownloadHour: number; timezone: string
  perDownload: number; perDownloadMax: number; childrenWithKeywords: number
  giphy: GiphyState
}

// GET /gifs/pending, /gifs/approved, /gifs/stats response shapes (see backend/app/schemas/__init__.py)
export type BackendGifCandidate = { id: number; child_id: string; title: string; keyword: string; downloaded_at: string }
export type BackendApprovedGif = { id: number; child_id: string; title: string; keyword: string; url: string }
export type BackendGifStats = {
  pending_count: number; approved_count: number; giphy_max_kept_on_disk: number
  daily_download_hour: number; timezone: string
  per_download: number; per_download_max: number; children_with_keywords: number
  giphy: GiphyState
}

export async function fetchGifStats(): Promise<GifStats> {
  const res = await fetch(`${API}/gifs/stats`)
  if (!res.ok) throw new Error(`GET gifs/stats failed: ${res.status}`)
  const d: BackendGifStats = await res.json()
  return {
    pendingCount: d.pending_count, approvedCount: d.approved_count, giphyMaxKeptOnDisk: d.giphy_max_kept_on_disk,
    dailyDownloadHour: d.daily_download_hour, timezone: d.timezone,
    perDownload: d.per_download, perDownloadMax: d.per_download_max, childrenWithKeywords: d.children_with_keywords, giphy: d.giphy,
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

function decidePendingGifs(ids: number[], decision: 'keep' | 'discard'): Promise<void> {
  return fetch(`${API}/gifs/pending/decide`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ decision, ids }),
  }).then(res => { if (!res.ok) throw new Error(`POST gifs/pending/decide failed: ${res.status}`) })
}

// POST /children/{id}/gifs/download response shape (see backend/app/schemas/__init__.py) —
// the same number as a night brings, so a parent can test the
// pipeline right after setting a child's keywords, instead of waiting for the nightly job.
export type BackendGifDownloadResult = { child_id: string; downloaded: number }

// What stopped the download, by the answer's code: each has its own sentence, with what to do.
const PROBLEMS: Record<number, 'noKeywords' | 'connectFirst' | 'hourlyLimit' | 'giphySilent' | 'diskFull'> = {
  400: 'noKeywords', 409: 'connectFirst', 429: 'hourlyLimit', 502: 'giphySilent', 507: 'diskFull',
}
class GifDownloadError extends Error {
  constructor(readonly status: number, readonly kind: string) { super(kind) }
}

export async function triggerGifDownload(childId: string): Promise<BackendGifDownloadResult> {
  const res = await fetch(`${API}/children/${childId}/gifs/download`, { method: 'POST' })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new GifDownloadError(res.status, body.error ?? String(res.status))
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
    <div className="card !p-2.5 flex flex-col gap-2">
      <img src={imgSrc} alt={gif.title} className="w-full h-32 object-contain rounded-xl bg-gray-100" />
      <span className="text-sm font-semibold" style={{ color: child?.color }}>{child?.name ?? gif.childId}</span>
      <div className="flex flex-col gap-1.5">{actions}</div>
    </div>
  )
}

export function GifDownloadButton({ child, onDownloaded }: {
  child: ChildSummary
  onDownloaded: () => void
}) {
  const t = useT()
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  const download = () => {
    setBusy(true)
    setMessage('')
    triggerGifDownload(child.id)
      .then(result => {
        setMessage(result.downloaded > 0 ? `✅ ${t('gifs.downloaded', { count: result.downloaded })}` : t('gifs.noneFound'))
        onDownloaded()
      })
      .catch(err => {
        // Not an answer at all: the backend is off or restarting.
        if (!(err instanceof GifDownloadError)) setMessage(`❌ ${t('gifs.backendSilent')}`)
        else if (err.status in PROBLEMS) setMessage(`${err.status === 429 ? '⏳' : '❌'} ${t(`gifs.${PROBLEMS[err.status]}`)}`)
        else setMessage(`❌ ${t('gifs.unexpected', { kind: err.kind })}`)
      })
      .finally(() => setBusy(false))
  }

  return (
    <div className="py-1.5">
      <div className="flex items-center gap-2">
        <span className="flex-1 min-w-0 text-sm font-semibold" style={{ color: child.color }}>{child.name}</span>
        <button onClick={download} disabled={busy} className="btn btn-soft">
          {busy ? `⏳ ${t('gifs.downloading')}` : `📥 ${t('gifs.downloadNow')}`}
        </button>
      </div>
      {message && <p role="status" className="text-sm">{message}</p>}
    </div>
  )
}

const GIPHY_SITE = 'developers.giphy.com'
const GIPHY_GUIDE = 'https://github.com/rbrackma/kids-tada/blob/main/docs/how-to/connect-giphy.md'

// Paste the key; the backend tries it with Giphy before keeping it, so the answer is immediate.
function GiphyKeyForm({ onChanged }: { onChanged: () => void }) {
  const t = useT()
  const [key, setKey] = useState('')
  const [state, setState] = useState<'idle' | 'checking' | 'refused' | 'limit' | 'silent' | 'failed'>('idle')

  const connect = () => {
    if (!key.trim() || state === 'checking') return
    setState('checking')
    fetch(`${API}/gifs/giphy-key`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ api_key: key.trim() }),
    })
      .then(res => {
        if (!res.ok) { setState(res.status === 422 ? 'refused' : res.status === 429 ? 'limit' : res.status === 502 ? 'silent' : 'failed'); return }
        setKey('')
        setState('idle')
        onChanged()
      })
      .catch(() => setState('failed'))
  }

  return (
    <>
      <Field label={t('gifs.connect.key')}>
        <input
          type="text" className="field font-mono" autoComplete="off" autoCapitalize="none" autoCorrect="off" spellCheck={false} maxLength={200}
          value={key} onChange={e => { setKey(e.target.value); setState(s => (s === 'checking' ? s : 'idle')) }} onKeyDown={e => e.key === 'Enter' && connect()}
        />
      </Field>
      {state !== 'idle' && state !== 'checking' && (
        <Note>{state === 'limit' ? t('gifs.hourlyLimit') : state === 'failed' ? t('common.failed') : t(`gifs.connect.${state}`)}</Note>
      )}
      <button type="button" onClick={connect} disabled={!key.trim() || state === 'checking'} className="btn btn-main">
        {state === 'checking' ? `⏳ ${t('gifs.connect.checking')}` : `🔌 ${t('gifs.connect.connect')}`}
      </button>
      <p className="text-sm text-gray-700">🔒 {t('gifs.connect.secret')}</p>
      <SecretHelp what="giphy" />
    </>
  )
}

// First on the page while there is no working key; folded at its end once there is one.
export function GiphyConnection({ state, onChanged }: { state: GiphyState; onChanged: () => void }) {
  const t = useT()
  const [failed, setFailed] = useState(false)
  const guide = <a href={GIPHY_GUIDE} target="_blank" rel="noreferrer" className="inline-flex items-center min-h-[2.75rem] text-sm font-semibold underline">📖 {t('gifs.connect.guide')} ↗</a>

  const change = (path: string, init: RequestInit) => {
    setFailed(false)
    fetch(`${API}${path}`, init)
      .then(res => { if (!res.ok) throw new Error(`${path} ${res.status}`); onChanged() })
      .catch(() => setFailed(true))
  }

  if (state === 'ok' || state === 'paused') {
    const on = state === 'ok'
    return (
      <Section anchor="gifs.connect" icon="🔌" title={t('gifs.connect.title')} help={t('gifs.connect.help')}>
        <div className={`card border-l-8 ${on ? 'border-green-500' : 'border-gray-300'}`}>
          <button
            type="button" role="switch" aria-checked={on} className="w-full min-h-[3.5rem] flex items-center gap-3 text-left"
            onClick={() => change('/gifs/giphy-paused', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ paused: on }) })}
          >
            <span className="flex-1 min-w-0">
              <span className="block text-base font-bold">{t(on ? 'gifs.connect.on' : 'gifs.connect.off')}</span>
              <span className="block text-sm text-gray-700">{t(on ? 'gifs.connect.onText' : 'gifs.connect.offText')}</span>
            </span>
            <span aria-hidden="true" className={`shrink-0 w-14 h-8 rounded-full p-1 transition-colors ${on ? 'bg-green-600' : 'bg-gray-300'}`}>
              <span className={`block w-6 h-6 rounded-full bg-white shadow transition-transform ${on ? 'translate-x-6' : ''}`} />
            </span>
          </button>
          {failed && <Note>{t('common.failed')}</Note>}
          <div className="mt-2 border-t border-gray-200">
            <RowFold title={<>🔑 {t('gifs.connect.keyTitle')}</>}>
              <div className="flex flex-col gap-3">
                <p className="text-sm">{t('gifs.connect.replace')}</p>
                <GiphyKeyForm onChanged={onChanged} />
                {guide}
                <button
                  type="button" className="btn btn-softbad"
                  onClick={() => { if (confirm(t('gifs.connect.confirmErase'))) change('/gifs/giphy-key', { method: 'DELETE' }) }}
                >🗑 {t('gifs.connect.erase')}</button>
              </div>
            </RowFold>
          </div>
        </div>
      </Section>
    )
  }

  return (
    <Section anchor="gifs.connect" icon="🔌" title={t('gifs.connect.title')}>
      <div className="card flex flex-col gap-3">
        {state === 'refused' ? <Note>⚠️ {t('gifs.connect.broken')}</Note> : <p className="text-sm">{t('gifs.connect.lead')}</p>}
        <ol className="list-decimal pl-5 flex flex-col gap-2 text-sm">
          <li><Rich text={t('gifs.connect.step1')} nodes={{ link: <a href={`https://${GIPHY_SITE}/dashboard/`} target="_blank" rel="noreferrer" className="font-semibold underline">{GIPHY_SITE} ↗</a> }} /></li>
          <li>{t('gifs.connect.step2')}</li>
          <li>{t('gifs.connect.step3')}</li>
        </ol>
        <GiphyKeyForm onChanged={onChanged} />
        {guide}
      </div>
    </Section>
  )
}

export function GifPendingReview({ children, connected, pendingCount, dailyDownloadHour, timezone, onDecided }: {
  children: ChildSummary[]
  connected: boolean
  pendingCount: number
  dailyDownloadHour: number
  timezone: string
  onDecided: () => void
}) {
  const t = useT()
  const [loaded, setLoaded] = useState(false)
  const [gifs, setGifs] = useState<GifCandidate[]>([])

  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)

  const load = () => { fetchPendingGifs().then(g => { setGifs(g); setLoaded(true) }).catch(() => {}) }

  // The list is read first, opened or not: the question names the number, and only those are decided.
  const decideAll = async (decision: 'keep' | 'discard') => {
    setBusy(true)
    setFailed(false)
    try {
      const all = await fetchPendingGifs()
      if (loaded) setGifs(all)
      if (all.length > 0 && confirm(t(decision === 'keep' ? 'gifs.confirmKeepAll' : 'gifs.confirmDiscardAll', { count: all.length }))) {
        await decidePendingGifs(all.map(g => g.id), decision)
        setGifs([])
      }
    } catch {
      setFailed(true)
      if (loaded) load()
    } finally {
      setBusy(false)
      onDecided()
    }
  }
  const forAll = pendingCount > 0 && (
    <>
      <button type="button" onClick={() => decideAll('keep')} disabled={busy} className="btn btn-good !px-3 whitespace-nowrap">✓ {t('gifs.keepAll')}</button>
      <button type="button" onClick={() => decideAll('discard')} disabled={busy} className="btn btn-softbad !px-3 whitespace-nowrap">✗ {t('gifs.discardAll')}</button>
    </>
  )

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
    <Section
      anchor="gifs.pending" icon="🎬" title={t('gifs.pendingTitle')} count={pendingCount}
      help={t('gifs.pendingHelp', { time: `${String(dailyDownloadHour).padStart(2, '0')}:00`, timezone })}
      aside={forAll && <span className="hidden sm:flex gap-2">{forAll}</span>}
    >
      {forAll && <div className="sm:hidden grid grid-cols-2 gap-2 mb-2">{forAll}</div>}
      {failed && <Note>{t('common.failed')}</Note>}
      {pendingCount === 0 && <p className="card text-sm">✓ {t('gifs.nonePending')}</p>}
      {pendingCount > 0 && !loaded && <button onClick={load} className="btn btn-main w-full">👀 {t('gifs.loadPending')}</button>}
      {loaded && gifs.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
          {gifs.map(g => (
            <GifCard
              key={g.id} gif={g} children={children} imgSrc={`${API}/gifs/pending/${g.id}/file`}
              actions={<>
                <button onClick={() => decide(g.id, 'keep')} className="btn btn-good !px-2">✓ {t('gifs.keep')}</button>
                <button onClick={() => decide(g.id, 'discard')} className="btn btn-softbad !px-2">✗ {t('gifs.discard')}</button>
              </>}
            />
          ))}
        </div>
      )}
      {connected && (
        <div className="card !py-1.5 mt-3 divide-y divide-gray-200">
          {children.map(child => <GifDownloadButton key={child.id} child={child} onDownloaded={handleDownloaded} />)}
        </div>
      )}
    </Section>
  )
}

// How many new GIFs per child each download brings. A free Giphy key allows 100 searches an hour, so
// the backend's maximum is 100 shared between the children: 50 each with two, 33 with three.
function GifsPerDownload({ stats, onSaved }: { stats: GifStats; onSaved: () => void }) {
  const t = useT()
  const [result, setResult] = useState<'saved' | 'failed' | null>(null)
  const { perDownload, perDownloadMax: max, childrenWithKeywords } = stats
  const choices = [...new Set([...[5, 10, 15, 20, 25, 33, 50, 75, 100].filter(n => n < max), max, perDownload])].sort((a, b) => a - b)

  const save = (value: number) => {
    setResult(null)
    fetch(`${API}/gifs/settings`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ per_download: value }),
    })
      .then(res => { if (!res.ok) throw new Error(`PUT gifs/settings failed: ${res.status}`); setResult('saved'); onSaved() })
      .catch(() => setResult('failed'))
  }

  return (
    <div className="card flex flex-col gap-2">
      <Field label={t('gifs.perDownload')}>
        <select className="field" value={perDownload} onChange={e => save(Number(e.target.value))}>
          {choices.map(n => <option key={n} value={n}>{n === max ? t('gifs.perDownloadMax', { count: n }) : n}</option>)}
        </select>
      </Field>
      <p className="text-sm text-gray-700">{t('gifs.perDownloadHelp', { count: Math.max(1, childrenWithKeywords), max })}</p>
      {result && <Note ok={result === 'saved'}>{t(result === 'saved' ? 'homework.aheadBonus.saved' : 'gifs.limitFailed')}</Note>}
    </div>
  )
}

const MAX_GIF_LIMIT = 10_000 // the backend's own bound (UpdateGifSettingsRequest)

// How many GIFs to keep at most: downloads pause there, and nothing is ever deleted (ADR-0067).
function GifLimit({ limit, approvedCount, onSaved }: { limit: number; approvedCount: number; onSaved: () => void }) {
  const t = useT()
  const [text, setText] = useState(String(limit))
  const [failed, setFailed] = useState(false)
  useEffect(() => setText(String(limit)), [limit])

  const value = Number(text)
  const valid = Number.isInteger(value) && value >= 1 && value <= MAX_GIF_LIMIT
  const save = () => {
    if (!valid || value === limit) return
    setFailed(false)
    fetch(`${API}/gifs/settings`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ max_kept: value }),
    })
      .then(res => { if (!res.ok) throw new Error(`PUT gifs/settings failed: ${res.status}`); onSaved() })
      .catch(() => setFailed(true))
  }

  return (
    <div className="card flex flex-col gap-2 mb-3">
      <Field label={t('gifs.limit')}>
        <div className="flex gap-2">
          <input
            type="number" inputMode="numeric" min={1} max={MAX_GIF_LIMIT} className="field flex-1 min-w-0"
            value={text} onChange={e => setText(e.target.value)} onKeyDown={e => e.key === 'Enter' && save()}
          />
          <button type="button" onClick={save} disabled={!valid || value === limit} className="btn btn-main shrink-0">{t('common.save')}</button>
        </div>
      </Field>
      <p className="text-sm text-gray-700">{t('gifs.limitHelp')}</p>
      {!valid && <Note>{t('gifs.limitWrong', { max: MAX_GIF_LIMIT })}</Note>}
      {failed && <Note>{t('gifs.limitFailed')}</Note>}
      {approvedCount >= limit && <p className="text-sm text-amber-800">⏸ {t('gifs.limitReached')}</p>}
    </div>
  )
}

export function GifKeptReview({ children, approvedCount, giphyMaxKeptOnDisk, onDecided }: {
  children: ChildSummary[]
  approvedCount: number
  giphyMaxKeptOnDisk: number
  onDecided: () => void
}) {
  const t = useT()
  const [loaded, setLoaded] = useState(false)
  const [gifs, setGifs] = useState<ApprovedGif[]>([])

  const load = () => { fetchApprovedGifs().then(g => { setGifs(g); setLoaded(true) }).catch(() => {}) }

  const retire = (id: number) => {
    decideGif(id, 'discard')
      .then(() => { setGifs(prev => prev.filter(g => g.id !== id)); onDecided() })
      .catch(() => {})
  }

  return (
    <Section
      fold="gifs.kept" icon="🗂️" title={t('gifs.keptTitle')} help={t('gifs.keptHelp')}
      aside={<span className="text-sm text-white/85">{approvedCount} / {giphyMaxKeptOnDisk}</span>}
    >
      <GifLimit limit={giphyMaxKeptOnDisk} approvedCount={approvedCount} onSaved={onDecided} />
      {!loaded ? (
        <button onClick={load} className="btn btn-glass w-full">🗂️ {t('gifs.loadKept')}</button>
      ) : gifs.length === 0 ? (
        <p className="text-sm text-white/85">{t('gifs.noneKept')}</p>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
          {gifs.map(g => (
            <GifCard
              key={g.id} gif={g} children={children} imgSrc={`${API}${g.url}`}
              actions={<button onClick={() => retire(g.id)} className="btn btn-softbad !px-2">✗ {t('common.remove')}</button>}
            />
          ))}
        </div>
      )}
    </Section>
  )
}

// ─── Giphy keywords, per child (backend/app/services/child_settings.py) ──────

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
  const t = useT()
  const [text, setText] = useState('')

  // data arrives async after the initial per-child fetch — sync the input once
  // it's known, and again whenever a save/reset changes it server-side.
  useEffect(() => {
    if (data) setText(data.keywords.join(' '))
  }, [data])

  if (!data) return null

  return (
    <div className="card flex flex-col gap-2">
      <label className="flex flex-col gap-1">
        <span className="text-sm font-semibold" style={{ color: child.color }}>{child.name}</span>
        <input
          type="text" className="field" placeholder={t('gifs.keywordsPlaceholder')}
          value={text} onChange={e => setText(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && onSave(child.id, text)}
        />
      </label>
      <div className="flex gap-2">
        <button onClick={() => onSave(child.id, text)} disabled={text === data.keywords.join(' ')} className="btn btn-main flex-1">{t('common.save')}</button>
        {data.isOverride && (
          <button onClick={() => onReset(child.id)} className="btn btn-soft" title={t('gifs.resetKeywordsHelp')}>↺ {t('gifs.resetKeywords')}</button>
        )}
      </div>
    </div>
  )
}

export function GiphyKeywordsManager({ children, keywordsByChild, stats, onSave, onReset, onStatsChanged }: {
  children: ChildSummary[]
  stats: GifStats
  onStatsChanged: () => void
  keywordsByChild: Record<string, GiphyKeywords>
  onSave: (childId: string, text: string) => void
  onReset: (childId: string) => void
}) {
  const t = useT()
  return (
    <Section icon="🔎" title={t('gifs.keywordsTitle')} help={t('gifs.keywordsHelp')}>
      <p className="mb-3 text-sm text-white/90">{t('gifs.keywordsLead')}</p>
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
        {/* Missing from a backend older than this page, as after a half-done update. */}
        {stats.perDownloadMax !== undefined && <GifsPerDownload stats={stats} onSaved={onStatsChanged} />}
      </div>
    </Section>
  )
}
