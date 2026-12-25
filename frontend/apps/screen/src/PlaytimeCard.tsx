import { useCallback, useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { useLocale } from '@kids-tada/i18n'
import { useT } from './i18n'

// A small 🎮 next to the child's name: tapping it shows today's play time in each place the
// child plays (Steam, Family Link) -- allowed hours, today's limit, played, left -- and what
// they can still earn by finishing lists. Hidden until tapped, on purpose: always-visible
// numbers would be a distraction more than a motivation.
//
// Data: GET /kiosk/children/{id}/playtime -- read-only, the child's own numbers, no
// token or account name. The services behind it can take seconds to answer, so the button doesn't
// wait for them: `/playtime/linked` says at once whether the child has a 🎮, and the numbers come in the
// background. Never put in the kiosk's offline cache (kiosk-cache-safe-changes), so a kiosk with
// no network simply has no 🎮. 🔄 in the window asks again, for minutes just earned.

type Hours = { mode: 'all' } | { mode: 'none' } | { mode: 'range'; from: string; to: string } | { mode: 'custom'; ranges: string[][] }
type Provider = {
  provider: 'steam' | 'family_link' | 'family_safety'; label: string; state: 'ok' | 'offline'
  limit_minutes?: number | null; remaining_minutes?: number | null
  // Steam and Windows (family_safety) -- and Family Link, whose module works them out from bedtime and school time
  // (an older module sends none: the card then shows the bedtime line instead).
  hours?: Hours | null; playable?: boolean; played_minutes?: number | null; played_is_estimate?: boolean
  // Family Link
  used_minutes?: number | null; locked?: boolean; bedtime?: { from: string | null; to: string | null } | null
  school?: { from: string | null; to: string | null } | null
}
// bundle_id: rules sharing it are one reward given in several places (ADR-0066).
type Earn = { provider: string; minutes: number; bundle_id?: string | null; task_lists: { id: string; label: string }[]; status: string }
type Playtime = { child: string; providers: Provider[]; earn: Earn[] }

const ICONS: Record<string, string> = { steam: '🎮', family_safety: '💻' }
const icon = (provider: string) => ICONS[provider] ?? '📱'
const earnTitle = (provider: string) =>
  provider === 'steam' ? 'playtime.earnSteamTitle' : provider === 'family_safety' ? 'playtime.earnComputerTitle' : 'playtime.earnScreenTitle'
const earnLine = (provider: string) =>
  provider === 'steam' ? 'playtime.earnSteam' : provider === 'family_safety' ? 'playtime.earnComputer' : 'playtime.earnScreen'

const REFRESH_MS = 30 * 60_000
const RETRY_MS = 15_000

function mins(m: number): string {
  const h = Math.floor(m / 60), r = m % 60
  if (!h) return `${r} min`
  return r ? `${h} h ${String(r).padStart(2, '0')}` : `${h} h`
}

type T = ReturnType<typeof useT>

function hoursLine(h: Hours | null | undefined, t: T): string {
  if (!h || h.mode === 'all') return t('playtime.hoursAll')
  if (h.mode === 'none') return t('playtime.hoursNone')
  if (h.mode === 'range') return t('playtime.hoursRange', { from: h.from, to: h.to === '24:00' ? t('playtime.midnight') : h.to })
  return t('playtime.hoursRanges', { ranges: h.ranges.map(([a, b]) => `${a}–${b}`).join(', ') })
}

// "la liste 2", "les listes 1 et 3" -- today's numbered sections (Liste N), like the
// reward cards; a rule whose lists aren't on screen today can't be earned today.
function listsLine(lists: { id: string }[], sectionIndex: Map<string, number>, t: T): string | null {
  const numbers = lists.map(l => sectionIndex.get(l.id)).filter((n): n is number => n != null).sort((a, b) => a - b)
  if (numbers.length === 0) return null
  if (numbers.length === 1) return t('playtime.oneList', { n: numbers[0] })
  return t('playtime.someLists', { list: numbers.slice(0, -1).join(', '), last: numbers[numbers.length - 1] })
}

const EARNED = ['pending', 'claimed', 'on_hold', 'granted', 'declined'] as const
function earnedText(status: string, t: T): string {
  return (EARNED as readonly string[]).includes(status) ? t(`playtime.earned.${status as typeof EARNED[number]}`) : status
}

export function PlaytimeButton({ api, childId, sectionIndex }: {
  api: string; childId: string; sectionIndex: Map<string, number>
}) {
  const [data, setData] = useState<Playtime | null>(null)
  const [linked, setLinked] = useState(false)
  const [loading, setLoading] = useState(true)
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null)
  const [failed, setFailed] = useState(false)
  const [open, setOpen] = useState(false)
  const t = useT()

  const load = useCallback(() => {
    setLoading(true)
    fetch(`${api}/kiosk/children/${childId}/playtime`)
      .then(r => (r.ok ? r.json() : Promise.reject(new Error(`playtime ${r.status}`))))
      .then(d => { setData(d); setUpdatedAt(new Date()); setFailed(false) })
      // One failed refresh doesn't take the button or the last numbers away; the window says they are old.
      .catch(() => setFailed(true))
      .finally(() => setLoading(false))
  }, [api, childId])

  useEffect(() => {
    let retry: ReturnType<typeof setTimeout> | undefined
    let gone = false
    const check = () => {
      fetch(`${api}/kiosk/children/${childId}/playtime/linked`)
        .then(r => { if (r.status >= 500) throw new Error(`linked ${r.status}`); return r.ok ? r.json() : null })
        .then(d => { if (!gone) setLinked(d?.linked === true) }) // an older backend doesn't know: the numbers decide
        // The backend is still starting, say.
        .catch(() => { if (!gone) retry = setTimeout(() => { check(); load() }, RETRY_MS) })
    }
    check()
    load()
    const id = setInterval(() => { check(); load() }, REFRESH_MS)
    return () => { gone = true; clearInterval(id); clearTimeout(retry) }
  }, [api, childId, load])

  if (data ? data.providers.length === 0 && data.earn.length === 0 : !linked) return null

  return (
    <>
      <button
        onClick={() => { load(); setOpen(true) }}
        className="w-10 h-10 md:w-12 md:h-12 shrink-0 flex items-center justify-center text-xl md:text-2xl leading-none rounded-full bg-white/15 hover:bg-white/25 active:scale-95"
        title={t('playtime.button')} aria-label={t('playtime.buttonHint')}
      >
        🎮
      </button>
      {open && createPortal((
        <PlaytimeDialog
          data={data} loading={loading} failed={failed} updatedAt={updatedAt} sectionIndex={sectionIndex}
          onRefresh={load} onClose={() => setOpen(false)}
        />
      ), document.body)}
    </>
  )
}

function PlaytimeDialog({ data, loading, failed, updatedAt, sectionIndex, onRefresh, onClose }: {
  data: Playtime | null; loading: boolean // null: the numbers aren't there yet, or couldn't be had
  failed: boolean; updatedAt: Date | null // the last try got no answer; when the numbers shown were had
  sectionIndex: Map<string, number>; onRefresh: () => void; onClose: () => void
}) {
  const t = useT()
  const locale = useLocale()
  // Only what can still be earned today, from lists on screen today: one big block each, with
  // every list to finish as its own bullet, so a child sees at once what to do for more play.
  const toEarn = (data?.earn ?? [])
    .filter(e => e.status === 'to_earn')
    .map(e => ({
      ...e,
      lists: e.task_lists
        .map(l => ({ ...l, n: sectionIndex.get(l.id) }))
        .filter((l): l is { id: string; label: string; n: number } => l.n != null)
        .sort((x, y) => x.n - y.n),
    }))
    .filter(e => e.lists.length > 0)
  // One offer per finished list: what a single tap gives in several places is one block.
  const offers: (typeof toEarn)[] = []
  for (const e of toEarn) {
    const same = e.bundle_id == null ? undefined : offers.find(o => o[0].bundle_id === e.bundle_id)
    if (same) same.push(e)
    else offers.push([e])
  }
  // Already earned today: a quieter line each, under the offer.
  const earnedLines = (data?.earn ?? [])
    .filter(e => e.status !== 'to_earn')
    .map(e => ({ ...e, lists: listsLine(e.task_lists, sectionIndex, t) }))
    .filter(e => e.lists !== null)

  return (
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-white text-gray-800 rounded-3xl shadow-2xl max-w-lg w-full max-h-[92vh] overflow-y-auto p-6 flex flex-col gap-4" onClick={e => e.stopPropagation()}>
        <div className="flex items-center gap-2">
          <h2 className="flex-1 min-w-0 text-xl font-bold">🎮 {t('playtime.title')}</h2>
          <button
            onClick={onRefresh} disabled={loading} title={t('topbar.refresh')} aria-label={t('topbar.refresh')}
            className="shrink-0 min-h-[2.75rem] px-3 flex items-center gap-1.5 rounded-full bg-sky-100 hover:bg-sky-200 text-sky-900 font-semibold active:scale-95 disabled:opacity-60"
          >
            <span aria-hidden="true" className={loading ? 'animate-spin' : ''}>🔄</span><span className="hidden sm:inline">{t('topbar.refresh')}</span>
          </button>
          <button onClick={onClose} className="shrink-0 w-11 h-11 text-2xl leading-none text-gray-500 hover:text-gray-700" aria-label={t('playtime.close')}>✕</button>
        </div>
        {data && updatedAt && (
          <p role="status" className="-mt-3 text-sm text-gray-600">
            {loading ? t('playtime.loading') : [
              failed && t('playtime.offline'),
              t('playtime.updatedAt', { time: updatedAt.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' }) }),
            ].filter(Boolean).join(' ')}
          </p>
        )}

        {(toEarn.length > 0 || earnedLines.length > 0) && (
          <div className="flex flex-col gap-3">
            {toEarn.length > 0 && <div className="text-xl font-extrabold">⭐ {t('playtime.canEarn')}</div>}
            {offers.map((parts, i) => (
              <div key={i} className="rounded-2xl bg-amber-50 border-2 border-amber-300 px-4 py-3 flex flex-col gap-1.5">
                {parts.map(e => (
                  <div key={e.provider} className="text-2xl font-black text-amber-900">
                    {icon(e.provider)} {t(earnTitle(e.provider), { time: mins(e.minutes) })}
                  </div>
                ))}
                <div className="text-base font-semibold text-amber-900/80">{t('playtime.finishLists')}</div>
                <ul className="flex flex-col gap-1">
                  {parts[0].lists.map(l => (
                    <li key={l.id} className="text-xl font-bold flex gap-2">
                      <span aria-hidden="true">☐</span>
                      <span>{t('playtime.listItem', { n: l.n, label: l.label })}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
            {earnedLines.map((e, i) => (
              <div key={i} className="text-base text-gray-500">
                ✔️ {t(earnLine(e.provider), { time: mins(e.minutes), lists: e.lists ?? '' })}
                <span> — {earnedText(e.status, t)}</span>
              </div>
            ))}
          </div>
        )}

        {!data && <p role="status" className="text-lg text-gray-600">{loading ? `⏳ ${t('playtime.loading')}` : t('playtime.offline')}</p>}

        {(data?.providers ?? []).map(p => (
          <div key={p.provider} className="rounded-2xl bg-sky-50 border border-sky-200 px-4 py-3 flex flex-col gap-1 text-base">
            <div className="font-bold">{icon(p.provider)} {p.label}</div>
            {p.state === 'offline' ? (
              <div className="text-gray-500">{t('playtime.offline')}</div>
            ) : p.provider !== 'family_link' ? (
              <>
                <div>{hoursLine(p.hours, t)}</div>
                {p.playable !== false && (
                  <>
                    <div>{p.limit_minutes == null ? t('playtime.noLimit') : t('playtime.dayTime', { time: mins(p.limit_minutes) })}</div>
                    {p.played_minutes != null && <div>{t(p.provider === 'steam' ? 'playtime.playedAbout' : 'playtime.usedAbout', { time: mins(p.played_minutes) })}</div>}
                    {p.remaining_minutes != null && <div className="font-semibold">{t('playtime.leftAbout', { time: mins(p.remaining_minutes) })}</div>}
                  </>
                )}
                {p.locked && <div>{t('playtime.locked')}</div>}
              </>
            ) : (
              <>
                {p.hours && <div>{hoursLine(p.hours, t)}</div>}
                <div>{p.limit_minutes == null ? t('playtime.noLimit') : t('playtime.dayTime', { time: mins(p.limit_minutes) })}</div>
                {p.used_minutes != null && <div>{t('playtime.used', { time: mins(p.used_minutes) })}</div>}
                {p.remaining_minutes != null && <div className="font-semibold">{t('playtime.left', { time: mins(p.remaining_minutes) })}</div>}
                {p.locked && <div>{t('playtime.locked')}</div>}
                {!p.hours && p.school?.from && p.school.to && <div className="text-gray-500">{t('playtime.school', { from: p.school.from, to: p.school.to })}</div>}
                {!p.hours && p.bedtime?.from && p.bedtime.to && <div className="text-gray-500">{t('playtime.bedtime', { from: p.bedtime.from, to: p.bedtime.to })}</div>}
              </>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
