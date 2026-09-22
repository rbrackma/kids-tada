import { useCallback, useEffect, useState } from 'react'
import { API, formatRelativeTime } from '../shared'

// Which containers are running and answering (ADR-0043). One card per container, so a new user
// sees at a glance what is part of the system, what is switched on, and what is not answering.
// The backend asks each container (GET /modules); this page only shows what it was told.

export type ModuleState = 'up' | 'down' | 'off' | 'unknown'

export type ModuleInfo = {
  container: string; title: string; description: string; optional: boolean
  profile: string | null; state: ModuleState; detail: string; warning: string
  docs: string | null; version: string | null; gitSha: string | null; startedAt: string | null
}

type BackendModule = {
  container: string; title: string; description: string; optional: boolean
  profile: string | null; state: ModuleState; detail: string; warning: string
  docs: string | null; version: string | null; git_sha: string | null; started_at: string | null
}

const REFRESH_MS = 20_000

export function useModules(): {
  modules: ModuleInfo[]; checkedAt: Date | null; unreachable: boolean; refreshing: boolean; refresh: () => void
} {
  const [modules, setModules] = useState<ModuleInfo[]>([])
  const [checkedAt, setCheckedAt] = useState<Date | null>(null)
  const [unreachable, setUnreachable] = useState(false)
  const [refreshing, setRefreshing] = useState(false)

  const refresh = useCallback(() => {
    setRefreshing(true)
    fetch(`${API}/modules`)
      .then(r => {
        if (!r.ok) throw new Error(String(r.status))
        return r.json()
      })
      .then((data: { checked_at: string; modules: BackendModule[] }) => {
        setModules(data.modules.map(m => ({
          container: m.container, title: m.title, description: m.description, optional: m.optional,
          profile: m.profile, state: m.state, detail: m.detail, warning: m.warning, docs: m.docs,
          version: m.version, gitSha: m.git_sha, startedAt: m.started_at,
        })))
        setCheckedAt(new Date(data.checked_at))
        setUnreachable(false)
      })
      // Keep the last good list on screen rather than blanking it: a stale "up" is flagged by the
      // banner below, a vanished panel would just look like a bug.
      .catch(() => setUnreachable(true))
      .finally(() => setRefreshing(false))
  }, [])

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, REFRESH_MS)
    return () => clearInterval(id)
  }, [refresh])

  return { modules, checkedAt, unreachable, refreshing, refresh }
}

const STATE_STYLE: Record<ModuleState, { label: string; colour: string; text: string }> = {
  up: { label: 'En marche', colour: '#16a34a', text: 'text-green-700' },
  down: { label: 'Ne répond pas', colour: '#dc2626', text: 'text-red-700' },
  off: { label: 'Non activé', colour: '#9ca3af', text: 'text-gray-500' },
  unknown: { label: 'Non vérifiable', colour: '#64748b', text: 'text-slate-600' },
}
const WARNING_COLOUR = '#f59e0b'

// The colour a module's tab (or card) should wear: a problem outranks everything, then a warning,
// then "answering", then "cannot tell", and "switched off" only when nothing in it is on.
export function healthColour(modules: ModuleInfo[], containers: string[]): string | undefined {
  const mine = modules.filter(m => containers.includes(m.container))
  if (mine.length === 0) return undefined
  if (mine.some(m => m.state === 'down')) return STATE_STYLE.down.colour
  if (mine.some(m => m.warning)) return WARNING_COLOUR
  if (mine.some(m => m.state === 'up')) return STATE_STYLE.up.colour
  if (mine.some(m => m.state === 'unknown')) return STATE_STYLE.unknown.colour
  return STATE_STYLE.off.colour
}

const REPO = 'https://github.com/rbrackma/kids-tada/blob/main/'

function Commands({ module: m }: { module: ModuleInfo }) {
  const name = m.container
  return (
    <div className="mt-2 pt-2 border-t border-gray-100 flex flex-col gap-1.5 text-xs text-gray-600">
      {m.state === 'off' && (
        <p>
          {m.profile
            ? <>Pour l'activer : ajoute <code className="font-mono">{m.profile}</code> à{' '}
                <code className="font-mono">COMPOSE_PROFILES</code> dans <code className="font-mono">.env</code>, puis
                {' '}<code className="font-mono select-all">sudo docker compose up -d</code>.</>
            : <>Ce module n'est pas configuré dans <code className="font-mono">.env</code>.</>}
        </p>
      )}
      <p className="font-semibold text-gray-700">Sur le NAS (SSH) :</p>
      {['stop', 'start', 'restart', 'logs --tail 50'].map(verb => (
        <code key={verb} className="block font-mono bg-gray-100 rounded px-2 py-1 select-all break-all">
          sudo docker compose {verb} {name}
        </code>
      ))}
      {m.docs && (
        <a
          href={`${REPO}${m.docs}`} target="_blank" rel="noreferrer"
          className="text-blue-600 hover:underline self-start"
        >
          Guide de ce module →
        </a>
      )}
    </div>
  )
}

function ModuleCard({ module: m }: { module: ModuleInfo }) {
  const [open, setOpen] = useState(false)
  const style = STATE_STYLE[m.state]
  return (
    <div
      className={`rounded-xl bg-white p-3 shadow flex flex-col gap-1 ${m.state === 'off' ? 'opacity-70' : ''}`}
      style={{ borderLeft: `6px solid ${m.warning ? WARNING_COLOUR : style.colour}` }}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="font-bold text-sm text-gray-900">{m.title}</div>
          <div className="font-mono text-[11px] text-gray-500 break-all">{m.container}</div>
        </div>
        <span className={`shrink-0 text-xs font-semibold ${style.text}`}>{style.label}</span>
      </div>

      <div className="text-xs text-gray-600">{m.description}</div>

      {m.version && (
        <div className="text-[11px] text-gray-500">
          <span className="font-mono">v{m.version}</span>
          {m.gitSha && <span className="font-mono"> ({m.gitSha.slice(0, 7)})</span>}
          {m.startedAt && <> · démarré {formatRelativeTime(m.startedAt)}</>}
        </div>
      )}
      {m.state !== 'up' && m.detail && <div className="text-xs text-gray-500">{m.detail}</div>}
      {m.warning && (
        <div className="text-xs rounded-md bg-amber-50 text-amber-800 px-2 py-1">⚠️ {m.warning}</div>
      )}

      <button
        onClick={() => setOpen(o => !o)}
        className="self-start mt-1 text-[11px] font-semibold text-blue-600 hover:underline"
        aria-expanded={open}
      >
        {open ? '▾ Masquer' : m.state === 'off' ? '▸ Comment l’activer' : '▸ Arrêter / démarrer'}
      </button>
      {open && <Commands module={m} />}
    </div>
  )
}

export default function ModulesPanel({ modules, checkedAt, unreachable, refreshing, onRefresh }: {
  modules: ModuleInfo[]; checkedAt: Date | null; unreachable: boolean; refreshing: boolean; onRefresh: () => void
}) {
  const running = modules.filter(m => m.state === 'up' && !m.warning).length
  const attention = modules.filter(m => m.state === 'down' || m.warning).length
  const off = modules.filter(m => m.state === 'off').length
  const core = modules.filter(m => !m.optional)
  const optional = modules.filter(m => m.optional)

  return (
    <section className="mb-6" aria-label="Modules">
      <div className="flex flex-wrap items-center gap-3 mb-3">
        <h2 className="text-lg font-semibold text-white">Modules</h2>
        {modules.length > 0 && (
          <div className="flex flex-wrap gap-2 text-xs font-semibold">
            <span className="px-2.5 py-1 rounded-full bg-green-100 text-green-800">{running} en marche</span>
            {attention > 0 && (
              <span className="px-2.5 py-1 rounded-full bg-red-100 text-red-700">{attention} à surveiller</span>
            )}
            {off > 0 && <span className="px-2.5 py-1 rounded-full bg-gray-100 text-gray-600">{off} non activé{off > 1 ? 's' : ''}</span>}
          </div>
        )}
        <div className="ml-auto flex items-center gap-2 text-xs text-white/70">
          {checkedAt && <span>vérifié {formatRelativeTime(checkedAt.toISOString())}</span>}
          <button
            onClick={onRefresh} disabled={refreshing}
            className="px-2.5 py-1 rounded-full bg-white/15 text-white hover:bg-white/25 disabled:opacity-60"
          >
            {refreshing ? '…' : '↻ Vérifier'}
          </button>
        </div>
      </div>

      {unreachable && (
        <div className="mb-3 rounded-xl bg-red-100 text-red-800 text-sm px-3 py-2">
          Le module principal (<code className="font-mono">kids-tada-backend</code>) ne répond pas : impossible de
          vérifier les autres modules{modules.length > 0 ? ' — l’état affiché est le dernier connu.' : '.'}
          {' '}<code className="font-mono select-all">sudo docker compose logs --tail 50 kids-tada-backend</code>
        </div>
      )}

      {modules.length === 0 && !unreachable && (
        <div className="text-sm text-white/70">Vérification en cours…</div>
      )}

      {core.length > 0 && (
        <>
          <div className="text-xs font-semibold uppercase tracking-wide text-white/60 mb-1.5">Toujours présents</div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3 mb-3">
            {core.map(m => <ModuleCard key={m.container} module={m} />)}
          </div>
        </>
      )}
      {optional.length > 0 && (
        <>
          <div className="text-xs font-semibold uppercase tracking-wide text-white/60 mb-1.5">Optionnels</div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
            {optional.map(m => <ModuleCard key={m.container} module={m} />)}
          </div>
        </>
      )}

      <p className="mt-3 text-xs text-white/60">
        Démarrer ou arrêter un module depuis cette page n'est pas possible aujourd'hui : il faudrait donner à un
        conteneur le contrôle de Docker (voir{' '}
        <a
          href={`${REPO}docs/adr/0043-admin-modules-panel-and-tabs.md`} target="_blank" rel="noreferrer"
          className="underline hover:text-white"
        >ADR-0043</a>
        ). Sous chaque carte, les commandes à taper sur le NAS.
      </p>
    </section>
  )
}
