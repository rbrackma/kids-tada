import { useCallback, useEffect, useState } from 'react'
import { createPortal } from 'react-dom'

// A small 🎮 next to the child's name: tapping it shows today's play time in each place the
// child plays (Steam, Family Link) -- allowed hours, today's limit, played, left -- and what
// they can still earn by finishing lists. Hidden until tapped, on purpose: always-visible
// numbers would be a distraction more than a motivation.
//
// Data: GET /kiosk/children/{id}/playtime -- read-only, the child's own numbers, no
// token or account name. Fetched live, never put in the kiosk's offline cache
// (kiosk-cache-safe-changes), so a kiosk with no network simply has no 🎮.

type Hours = { mode: 'all' } | { mode: 'none' } | { mode: 'range'; from: string; to: string } | { mode: 'custom'; ranges: string[][] }
type Provider = {
  provider: 'steam' | 'family_link'; label: string; state: 'ok' | 'offline'
  limit_minutes?: number | null; remaining_minutes?: number | null
  // Steam -- and Family Link, whose module works them out from bedtime and school time
  // (an older module sends none: the card then shows the bedtime line instead).
  hours?: Hours | null; playable?: boolean; played_minutes?: number | null; played_is_estimate?: boolean
  // Family Link
  used_minutes?: number | null; locked?: boolean; bedtime?: { from: string | null; to: string | null } | null
  school?: { from: string | null; to: string | null } | null
}
type Earn = { provider: string; minutes: number; task_lists: { id: string; label: string }[]; status: string }
type Playtime = { child: string; providers: Provider[]; earn: Earn[] }

const REFRESH_MS = 30 * 60_000

function mins(m: number): string {
  const h = Math.floor(m / 60), r = m % 60
  if (!h) return `${r} min`
  return r ? `${h} h ${String(r).padStart(2, '0')}` : `${h} h`
}

function hoursLine(h: Hours | null | undefined): string {
  if (!h || h.mode === 'all') return 'Tu peux jouer toute la journée'
  if (h.mode === 'none') return "Pas de jeu prévu aujourd'hui"
  if (h.mode === 'range') return `Heures de jeu : de ${h.from} à ${h.to.replace('24:00', 'minuit')}`
  return `Heures de jeu : ${h.ranges.map(([a, b]) => `${a}–${b}`).join(', ')}`
}

// "la liste 2", "les listes 1 et 3" -- today's numbered sections (Liste N), like the
// reward cards; a rule whose lists aren't on screen today can't be earned today.
function listsLine(lists: { id: string }[], sectionIndex: Map<string, number>): string | null {
  const numbers = lists.map(l => sectionIndex.get(l.id)).filter((n): n is number => n != null).sort((a, b) => a - b)
  if (numbers.length === 0) return null
  if (numbers.length === 1) return `la liste ${numbers[0]}`
  return `les listes ${numbers.slice(0, -1).join(', ')} et ${numbers[numbers.length - 1]}`
}

const EARNED_TEXT: Record<string, string> = {
  pending: 'gagné : va le réclamer sous ta liste',
  claimed: 'demandé',
  on_hold: 'Papa ou Maman décide',
  granted: 'gagné ✓',
  declined: "pas aujourd'hui",
}

export function PlaytimeButton({ api, childId, sectionIndex }: {
  api: string; childId: string; sectionIndex: Map<string, number>
}) {
  const [data, setData] = useState<Playtime | null>(null)
  const [open, setOpen] = useState(false)

  const load = useCallback(() => {
    fetch(`${api}/kiosk/children/${childId}/playtime`)
      .then(r => (r.ok ? r.json() : null))
      .then(d => setData(d))
      .catch(() => {})
  }, [api, childId])

  useEffect(() => {
    load()
    const id = setInterval(load, REFRESH_MS)
    return () => clearInterval(id)
  }, [load])

  if (!data || (data.providers.length === 0 && data.earn.length === 0)) return null

  return (
    <>
      <button
        onClick={() => { load(); setOpen(true) }}
        className="w-12 h-12 shrink-0 flex items-center justify-center text-2xl leading-none rounded-full bg-white/15 hover:bg-white/25 active:scale-95"
        title="Mon temps de jeu" aria-label="Mon temps de jeu aujourd'hui"
      >
        🎮
      </button>
      {open && createPortal(<PlaytimeDialog data={data} sectionIndex={sectionIndex} onClose={() => setOpen(false)} />, document.body)}
    </>
  )
}

function PlaytimeDialog({ data, sectionIndex, onClose }: {
  data: Playtime; sectionIndex: Map<string, number>; onClose: () => void
}) {
  const earnLines = data.earn
    .map(e => ({ ...e, lists: listsLine(e.task_lists, sectionIndex) }))
    .filter(e => e.lists !== null)

  return (
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-white text-gray-800 rounded-3xl shadow-2xl max-w-md w-full p-6 flex flex-col gap-4" onClick={e => e.stopPropagation()}>
        <div className="flex justify-between items-center">
          <h2 className="text-xl font-bold">🎮 Mon temps de jeu aujourd'hui</h2>
          <button onClick={onClose} className="text-2xl leading-none px-2 text-gray-400 hover:text-gray-700" aria-label="Fermer">✕</button>
        </div>

        {data.providers.map(p => (
          <div key={p.provider} className="rounded-2xl bg-sky-50 border border-sky-200 px-4 py-3 flex flex-col gap-1 text-base">
            <div className="font-bold">{p.provider === 'steam' ? '🎮' : '📱'} {p.label}</div>
            {p.state === 'offline' ? (
              <div className="text-gray-500">Pas de nouvelles pour l'instant.</div>
            ) : p.provider === 'steam' ? (
              <>
                <div>{hoursLine(p.hours)}</div>
                {p.playable !== false && (
                  <>
                    <div>{p.limit_minutes == null ? 'Pas de limite de temps' : `Temps du jour : ${mins(p.limit_minutes)}`}</div>
                    {p.played_minutes != null && <div>Déjà joué : environ {mins(p.played_minutes)}</div>}
                    {p.remaining_minutes != null && <div className="font-semibold">Il te reste environ {mins(p.remaining_minutes)}</div>}
                  </>
                )}
              </>
            ) : (
              <>
                {p.hours && <div>{hoursLine(p.hours)}</div>}
                <div>{p.limit_minutes == null ? 'Pas de limite de temps' : `Temps du jour : ${mins(p.limit_minutes)}`}</div>
                {p.used_minutes != null && <div>Déjà utilisé : {mins(p.used_minutes)}</div>}
                {p.remaining_minutes != null && <div className="font-semibold">Il te reste {mins(p.remaining_minutes)}</div>}
                {p.locked && <div>🔒 Bloqué en ce moment</div>}
                {!p.hours && p.school?.from && p.school.to && <div className="text-gray-500">🏫 École : {p.school.from} → {p.school.to}</div>}
                {!p.hours && p.bedtime?.from && p.bedtime.to && <div className="text-gray-500">🌙 Coucher : {p.bedtime.from} → {p.bedtime.to}</div>}
              </>
            )}
          </div>
        ))}

        {earnLines.length > 0 && (
          <div className="flex flex-col gap-1">
            <div className="font-bold">Tu peux gagner :</div>
            {earnLines.map((e, i) => (
              <div key={i} className={e.status === 'to_earn' ? 'text-base' : 'text-base text-gray-500'}>
                {e.status === 'to_earn' ? '⭐' : '✔️'} +{mins(e.minutes)} {e.provider === 'steam' ? 'de jeu Steam' : "d'écran"} en finissant {e.lists}
                {e.status !== 'to_earn' && <span> — {EARNED_TEXT[e.status] ?? e.status}</span>}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
