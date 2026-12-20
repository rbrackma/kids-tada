import { useCallback, useEffect, useState } from 'react'
import { API, formatRelativeTime, useRewardUnitIcon } from '../shared'
import { HistoryList } from '../ui'

// Homework: the school module's own admin surface (Pronote or Schulmanager), and the grade rules the main module hosts for it.

// ─── Homework provider module (ADR-0022) ────────────────────────────────────
//
// The admin app talks to the module directly rather than through the backend:
// its admin surface is its own (another country's module is free to expose a
// different one), and the backend only ever speaks the country-agnostic
// provider contract. The module allows this origin in its CORS config.

// Which school module that is (Pronote on 8001, Schulmanager on 8006, ADR-0055)
// is the backend's to say. Asked once; Pronote's port when the backend cannot answer.
const moduleUrl = (port: number) => `${window.location.protocol}//${window.location.hostname}:${port}`
export let HOMEWORK_API = moduleUrl(8001)
export let HOMEWORK_CONTAINER = 'kids-tada-school-pronote'
let located: Promise<void> | null = null

export function locateHomeworkModule(): Promise<void> {
  located ??= fetch(`${API}/homework/provider`)
    .then(res => (res.ok ? res.json() : null))
    .then((p: { port: number | null; container: string | null } | null) => {
      if (p?.port) HOMEWORK_API = moduleUrl(p.port)
      if (p?.container) HOMEWORK_CONTAINER = p.container
    })
    .catch(() => undefined)
  return located
}

export type SyncStatus = {
  childId: string; name: string; schoolClass: string; status: string; detail: string
  lastRunAt: string | null; lastSuccessAt: string | null
  homeworkTotal: number; pendingSync: number
}

export type ModuleSubject = {
  id: number; schoolYearId: number; name: string; displayName: string
  color: string; homeworkCount: number
}

export type SchoolYear = {
  id: number; label: string; startsOn: string; endsOn: string
  isActive: boolean; homeworkCount: number
}

export async function fetchModuleStatus(): Promise<SyncStatus[]> {
  const res = await fetch(`${HOMEWORK_API}/admin/status`)
  if (!res.ok) throw new Error(`status ${res.status}`)
  return (await res.json()).map((s: Record<string, never>) => ({
    childId: s['child_id'], name: s['name'], schoolClass: s['school_class'],
    status: s['status'], detail: s['detail'],
    lastRunAt: s['last_run_at'], lastSuccessAt: s['last_success_at'],
    homeworkTotal: s['homework_total'], pendingSync: s['pending_sync'],
  }))
}

export async function fetchModuleSubjects(): Promise<ModuleSubject[]> {
  const res = await fetch(`${HOMEWORK_API}/admin/subjects`)
  if (!res.ok) throw new Error(`subjects ${res.status}`)
  return (await res.json()).map((s: Record<string, never>) => ({
    id: s['id'], schoolYearId: s['school_year_id'], name: s['name'],
    displayName: s['display_name'], color: s['color'], homeworkCount: s['homework_count'],
  }))
}

export async function fetchSchoolYears(): Promise<SchoolYear[]> {
  const res = await fetch(`${HOMEWORK_API}/admin/school-years`)
  if (!res.ok) throw new Error(`years ${res.status}`)
  return (await res.json()).map((y: Record<string, never>) => ({
    id: y['id'], label: y['label'], startsOn: y['starts_on'], endsOn: y['ends_on'],
    isActive: y['is_active'], homeworkCount: y['homework_count'],
  }))
}

// Completions live on the *backend*, not the module — that is where the coin
// ledger is, and undoing has to move coins as well as un-tick upstream.
export type HomeworkCompletion = {
  id: string; childId: string; subject: string; dueDate: string
  coinsAwarded: number; aheadOfHorizon: boolean; completedAt: string; undoneAt: string | null
}

// Today's ticks stay open in the card; older ones are paged behind « Historique » (ADR-0053),
// continuing from the last one shown (its time and id: homework ids are strings).
export async function fetchHomeworkCompletions(
  scope: 'current' | 'history' = 'current', limit = 200, last: HomeworkCompletion | null = null,
): Promise<HomeworkCompletion[]> {
  const params = new URLSearchParams({ scope, limit: String(limit) })
  if (last) { params.set('before', last.completedAt); params.set('before_id', last.id) }
  const res = await fetch(`${API}/homework/completions?${params}`)
  if (!res.ok) throw new Error(`completions ${res.status}`)
  return (await res.json()).map((c: Record<string, never>) => ({
    id: c['id'], childId: c['child_id'], subject: c['subject'], dueDate: c['due_date'],
    coinsAwarded: c['coins_awarded'], aheadOfHorizon: c['ahead_of_horizon'],
    completedAt: c['completed_at'], undoneAt: c['undone_at'],
  }))
}

export function syncStatusLabel(status: string): { text: string; className: string } {
  if (status === 'ok') return { text: 'OK', className: 'bg-green-100 text-green-700' }
  if (status === 'error') return { text: 'Erreur', className: 'bg-red-100 text-red-700' }
  return { text: 'Jamais lancé', className: 'bg-gray-100 text-gray-600' }
}

export function SubjectRow({ subject, onSave }: {
  subject: ModuleSubject
  onSave: (id: number, patch: { color?: string; display_name?: string }) => void
}) {
  const [color, setColor] = useState(subject.color)
  const [displayName, setDisplayName] = useState(subject.displayName)

  // The module seeds colours from what the school's own system publishes, so
  // an untouched row already looks right — this is an override, not a blank.
  const dirty = color !== subject.color || displayName !== subject.displayName

  return (
    <div className="flex items-center gap-2 flex-wrap py-1.5 border-b last:border-b-0">
      <input
        type="color"
        className="w-9 h-9 rounded cursor-pointer border"
        value={color}
        onChange={e => setColor(e.target.value)}
        aria-label={`Couleur ${subject.name}`}
      />
      <span className="text-sm font-mono text-gray-500 w-20 shrink-0">{color}</span>
      <span className="text-sm font-semibold flex-1 min-w-[8rem]">{subject.name}</span>
      <input
        className="border rounded-lg px-2 py-1 text-sm w-44"
        placeholder="Nom affiché (optionnel)"
        value={displayName}
        onChange={e => setDisplayName(e.target.value)}
      />
      <span className="text-xs text-gray-400 w-16 text-right">{subject.homeworkCount} devoirs</span>
      <button
        disabled={!dirty}
        onClick={() => onSave(subject.id, { color, display_name: displayName })}
        className={`px-3 py-1 rounded-lg text-sm font-semibold ${
          dirty ? 'bg-blue-500 text-white hover:bg-blue-600' : 'bg-gray-100 text-gray-300'
        }`}
      >
        Enregistrer
      </button>
    </div>
  )
}

export function HomeworkCompletionRow({ c, undoing, onUndo }: {
  c: HomeworkCompletion; undoing: string | null; onUndo: (c: HomeworkCompletion) => void
}) {
  const icon = useRewardUnitIcon()
  return (
    <div className="flex items-center gap-2 flex-wrap py-1.5 border-b last:border-b-0">
      <span className={`text-sm font-semibold ${c.undoneAt ? 'line-through text-gray-400' : ''}`}>
        {c.subject}
      </span>
      <span className="text-xs text-gray-400">
        pour le {new Date(`${c.dueDate}T00:00:00`).toLocaleDateString('fr-FR', {
          day: 'numeric', month: 'short',
        })}
      </span>
      {c.coinsAwarded > 0 && !c.undoneAt && (
        <span className="text-xs font-semibold text-amber-600">
          {icon} {c.coinsAwarded}{c.aheadOfHorizon ? ' (avance)' : ''}
        </span>
      )}
      <span className="text-xs text-gray-400">{formatRelativeTime(c.completedAt)}</span>
      <span className="ml-auto">
        {c.undoneAt ? (
          <span className="text-xs text-gray-400">annulé</span>
        ) : (
          <button
            disabled={undoing === c.id}
            onClick={() => onUndo(c)}
            className={`px-3 py-1 rounded-lg text-sm font-semibold ${
              undoing === c.id
                ? 'bg-gray-100 text-gray-300'
                : 'bg-gray-100 hover:bg-gray-200 text-gray-700'
            }`}
          >
            ↩ Annuler
          </button>
        )}
      </span>
    </div>
  )
}

export function HomeworkCompletionsCard({ completions, undoing, onUndo, historyKey }: {
  completions: HomeworkCompletion[]; undoing: string | null
  onUndo: (c: HomeworkCompletion) => void
  historyKey: number
}) {
  return (
    <div className="mb-4">
      <div className="bg-white rounded-2xl px-4 py-3 shadow">
        <h3 className="text-sm font-semibold text-gray-700 mb-1">Devoirs cochés aujourd'hui</h3>
        <p className="text-xs text-gray-400 mb-2">
          Annuler rend les pièces et décoche aussi le devoir dans le module école. Le devoir
          redevient à faire sur le kiosque. Les jours d'avant sont dans l'historique ci-dessous.
        </p>
        {completions.length === 0 && (
          <p className="text-sm text-gray-500">Aucun devoir coché aujourd'hui.</p>
        )}
        {completions.map(c => <HomeworkCompletionRow key={c.id} c={c} undoing={undoing} onUndo={onUndo} />)}
      </div>
      <HistoryList<HomeworkCompletion>
        label="🕘 Devoirs cochés les jours d'avant"
        fetchPage={(_beforeId, limit, last) => fetchHomeworkCompletions('history', limit, last)}
        getId={c => c.id}
        renderItem={c => (
          <div className="bg-white rounded-xl px-3 shadow">
            <HomeworkCompletionRow c={c} undoing={undoing} onUndo={onUndo} />
          </div>
        )}
        reloadKey={historyKey}
      />
    </div>
  )
}

export function HomeworkModuleManager() {
  const [status, setStatus] = useState<SyncStatus[]>([])
  const [subjects, setSubjects] = useState<ModuleSubject[]>([])
  const [years, setYears] = useState<SchoolYear[]>([])
  const [reachable, setReachable] = useState<'checking' | 'ok' | 'down'>('checking')
  const [syncing, setSyncing] = useState(false)
  const [yearFilter, setYearFilter] = useState<number | null>(null)
  const [completions, setCompletions] = useState<HomeworkCompletion[]>([])
  const [undoing, setUndoing] = useState<string | null>(null)
  const [historyKey, setHistoryKey] = useState(0)
  // Set once and rarely touched again: folded, with the colours themselves in the title bar.
  const [coloursOpen, setColoursOpen] = useState(false)

  const reload = useCallback(() => {
    // Completions come from the backend and must not be lost just because the
    // module is unreachable — undo is exactly what a parent reaches for when
    // something has gone wrong.
    fetchHomeworkCompletions().then(setCompletions).catch(() => setCompletions([]))
    locateHomeworkModule()
      .then(() => Promise.all([fetchModuleStatus(), fetchModuleSubjects(), fetchSchoolYears()]))
      .then(([s, subj, y]) => {
        setStatus(s); setSubjects(subj); setYears(y); setReachable('ok')
        if (yearFilter === null) {
          setYearFilter(y.find(year => year.isActive)?.id ?? y[0]?.id ?? null)
        }
      })
      .catch(() => setReachable('down'))
  }, [yearFilter])

  useEffect(() => { reload() }, [reload])

  const runSync = async () => {
    setSyncing(true)
    try {
      await fetch(`${HOMEWORK_API}/sync`, { method: 'POST' })
      reload()
    } catch {
      setReachable('down')
    } finally {
      setSyncing(false)
    }
  }

  const undoCompletion = async (c: HomeworkCompletion) => {
    setUndoing(c.id)
    try {
      const res = await fetch(`${API}/children/${c.childId}/homework/${c.id}/uncomplete`, {
        method: 'POST',
      })
      if (!res.ok) {
        // 503 = module down, so the upstream tick could not be cleared. Saying
        // so is better than a silent no-op that looks like it worked.
        window.alert(res.status === 503
          ? "Le module devoirs est injoignable — réessaie quand il sera de retour."
          : "Impossible d'annuler ce devoir.")
      }
      reload()
      setHistoryKey(k => k + 1)
    } finally {
      setUndoing(null)
    }
  }

  const saveSubject = async (id: number, patch: { color?: string; display_name?: string }) => {
    await fetch(`${HOMEWORK_API}/admin/subjects/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    })
    reload()
  }

  const patchYear = async (id: number, patch: { label?: string; is_active?: boolean }) => {
    await fetch(`${HOMEWORK_API}/admin/school-years/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    })
    reload()
  }

  // Nothing configured at all is the normal state for a household without a
  // school system the module supports — say so plainly instead of showing an
  // empty dashboard that reads as breakage.
  if (reachable === 'down') {
    return (
      <section className="mb-8">
        <h2 className="text-lg font-semibold text-white mb-3">📚 Module devoirs</h2>
        <div className="bg-white rounded-2xl px-4 py-3 shadow text-sm text-gray-500 mb-4">
          Module injoignable sur <code className="font-mono">{HOMEWORK_API}</code>. C'est normal
          s'il n'est pas déployé ; sinon vérifie le conteneur <code className="font-mono">{HOMEWORK_CONTAINER}</code>.
        </div>
        {/* Still listed while the module is down: a parent looking for undo is
            usually here *because* something went wrong. The undo itself needs
            the module (it un-ticks upstream too) and will say so if it fails. */}
        <HomeworkCompletionsCard
          completions={completions} undoing={undoing} onUndo={undoCompletion} historyKey={historyKey}
        />
      </section>
    )
  }

  const shownSubjects = subjects.filter(s => yearFilter === null || s.schoolYearId === yearFilter)

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">📚 Module devoirs</h2>
      <p className="text-xs text-white/50 mb-3">
        Les devoirs viennent du système de l'école, pas de Google Tasks. Le module garde sa
        propre base ; ici tu règles les couleurs par matière et les années scolaires.
      </p>

      {/* Connection health, per child */}
      <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4 flex flex-col gap-2">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-gray-700">Connexion</h3>
          <button
            disabled={syncing}
            onClick={runSync}
            className={`px-3 py-1.5 rounded-lg text-sm font-semibold ${
              syncing ? 'bg-gray-100 text-gray-400' : 'bg-blue-500 text-white hover:bg-blue-600'
            }`}
          >
            {syncing ? 'Synchronisation…' : '🔄 Synchroniser maintenant'}
          </button>
        </div>
        {status.length === 0 && (
          <p className="text-sm text-gray-500">Aucun enfant configuré dans le module.</p>
        )}
        {status.map(s => {
          const label = syncStatusLabel(s.status)
          return (
            <div key={s.childId} className="flex items-center gap-2 flex-wrap text-sm border-t pt-2">
              <span className="font-semibold">{s.name}</span>
              {s.schoolClass && <span className="text-gray-500">{s.schoolClass}</span>}
              <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${label.className}`}>
                {label.text}
              </span>
              <span className="text-xs text-gray-400">
                {s.homeworkTotal} devoirs
                {s.pendingSync > 0 && ` · ${s.pendingSync} en attente d'envoi`}
              </span>
              <span className="ml-auto text-xs text-gray-400">
                {s.lastSuccessAt ? `dernière sync ${formatRelativeTime(s.lastSuccessAt)}` : 'jamais'}
              </span>
              {s.status === 'error' && s.detail && (
                <p className="w-full text-xs text-red-500 font-mono break-all">{s.detail}</p>
              )}
            </div>
          )
        })}
      </div>

      {/* School years */}
      <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4">
        <h3 className="text-sm font-semibold text-gray-700 mb-2">Années scolaires</h3>
        {years.length === 0 && <p className="text-sm text-gray-500">Aucune année pour l'instant.</p>}
        {years.map(y => (
          <div key={y.id} className="flex items-center gap-2 flex-wrap py-1.5 border-b last:border-b-0">
            <input
              className="border rounded-lg px-2 py-1 text-sm w-32"
              defaultValue={y.label}
              onBlur={e => e.target.value !== y.label && patchYear(y.id, { label: e.target.value })}
            />
            <span className="text-xs text-gray-400">{y.homeworkCount} devoirs</span>
            {y.isActive ? (
              <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-green-100 text-green-700">
                Année en cours
              </span>
            ) : (
              <button
                onClick={() => patchYear(y.id, { is_active: true })}
                className="px-3 py-1 rounded-lg text-sm bg-gray-100 hover:bg-gray-200"
              >
                Définir comme année en cours
              </button>
            )}
          </div>
        ))}
      </div>

      <HomeworkCompletionsCard
        completions={completions} undoing={undoing} onUndo={undoCompletion} historyKey={historyKey}
      />

      {/* Subject colours — what the kiosk renders on each homework card */}
      <div className="bg-white rounded-2xl px-4 py-3 shadow">
        <div className={`flex items-center justify-between gap-2 flex-wrap ${coloursOpen ? 'mb-2' : ''}`}>
          <button
            onClick={() => setColoursOpen(o => !o)}
            aria-expanded={coloursOpen}
            className="flex items-center gap-2 flex-wrap text-left min-w-0"
          >
            <span className="inline-block w-3 text-gray-500">{coloursOpen ? '▾' : '▸'}</span>
            <h3 className="text-sm font-semibold text-gray-700">Couleurs par matière</h3>
            {!coloursOpen && (
              <span className="flex items-center gap-1 flex-wrap" aria-hidden="true">
                {shownSubjects.map(s => (
                  <span
                    key={s.id}
                    title={s.displayName || s.name}
                    className="inline-block w-3.5 h-3.5 rounded-full border border-black/10"
                    style={{ backgroundColor: s.color }}
                  />
                ))}
              </span>
            )}
          </button>
          {coloursOpen && years.length > 1 && (
            <select
              className="border rounded-lg px-2 py-1 text-sm"
              value={yearFilter ?? ''}
              onChange={e => setYearFilter(Number(e.target.value))}
            >
              {years.map(y => <option key={y.id} value={y.id}>{y.label}</option>)}
            </select>
          )}
        </div>
        {coloursOpen && shownSubjects.length === 0 && (
          <p className="text-sm text-gray-500">
            Aucune matière encore — lance une synchronisation.
          </p>
        )}
        {coloursOpen && shownSubjects.map(s => (
          <SubjectRow key={s.id} subject={s} onSave={saveSubject} />
        ))}
      </div>
    </section>
  )
}

// ─── Grades on the kiosk (ADR-0028) ─────────────────────────────────────────
//
// One household-wide setting: the grading scale (e.g. France's 0-20) and the
// range within it that is "good enough" — both to show a child at all, and
// to pay a coin for. Lives on the backend (it's coin/display policy, not
// Pronote data), unlike the module-hosted subject colours above.

export type GradeSettings = { scaleMax: number; coinThresholdMin: number; coinThresholdMax: number }

export type BackendGradeSettings = {
  scale_max: number; coin_threshold_min: number; coin_threshold_max: number
}

export function fromBackendGradeSettings(d: BackendGradeSettings): GradeSettings {
  return { scaleMax: d.scale_max, coinThresholdMin: d.coin_threshold_min, coinThresholdMax: d.coin_threshold_max }
}

export async function fetchGradeSettings(): Promise<GradeSettings> {
  const res = await fetch(`${API}/admin/grade-settings`)
  if (!res.ok) throw new Error(`grade-settings ${res.status}`)
  return fromBackendGradeSettings(await res.json())
}

export function saveGradeSettings(settings: GradeSettings): Promise<Response> {
  return fetch(`${API}/admin/grade-settings`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      scale_max: settings.scaleMax,
      coin_threshold_min: settings.coinThresholdMin,
      coin_threshold_max: settings.coinThresholdMax,
    }),
  })
}

export function GradeSettingsManager() {
  const [saved, setSaved] = useState<GradeSettings | null>(null)
  const [scaleMax, setScaleMax] = useState(20)
  const [min, setMin] = useState(16)
  const [max, setMax] = useState(20)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    fetchGradeSettings().then(s => {
      setSaved(s); setScaleMax(s.scaleMax); setMin(s.coinThresholdMin); setMax(s.coinThresholdMax)
    }).catch(() => setSaved(null))
  }, [])

  const dirty = saved !== null && (
    scaleMax !== saved.scaleMax || min !== saved.coinThresholdMin || max !== saved.coinThresholdMax
  )

  const save = async () => {
    setSaving(true)
    try {
      const res = await saveGradeSettings({ scaleMax, coinThresholdMin: min, coinThresholdMax: max })
      if (res.ok) {
        const updated = fromBackendGradeSettings(await res.json())
        setSaved(updated)
      } else {
        window.alert("Plage invalide — vérifie que min ≤ max ≤ note maximale.")
      }
    } finally {
      setSaving(false)
    }
  }

  // A slider's own onChange can't see the other slider's value mid-drag, so
  // each clamps against the other's *current* state rather than trusting the
  // dragged value alone — otherwise a fast drag could momentarily invert them.
  const onMinChange = (value: number) => setMin(Math.min(value, max))
  const onMaxChange = (value: number) => setMax(Math.max(value, min))

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🌟 Notes</h2>
      <p className="text-xs text-white/50 mb-3">
        Une nouvelle note dans cette plage apparaît tout en haut de l'écran du kiosque ; l'enfant
        la coche pour gagner une pièce. En dehors de la plage, la note n'est simplement pas
        montrée — pas de mise en avant inutile des mauvaises notes.
      </p>
      <div className="bg-white rounded-2xl px-4 py-4 shadow flex flex-col gap-4">
        <label className="flex items-center gap-3 text-sm">
          <span className="font-medium text-gray-700 shrink-0">Notée sur</span>
          <input
            type="number"
            min={1}
            className="border rounded-lg px-2 py-1 w-20 text-sm"
            value={scaleMax}
            onChange={e => setScaleMax(Number(e.target.value))}
          />
        </label>

        <div className="flex flex-col gap-1">
          <div className="flex items-center justify-between text-sm">
            <span className="font-medium text-gray-700">Plage qui rapporte une pièce</span>
            <span className="font-mono text-gray-500">{min} – {max} / {scaleMax}</span>
          </div>
          <input
            type="range" min={0} max={scaleMax} step={0.5}
            value={min}
            onChange={e => onMinChange(Number(e.target.value))}
            aria-label="Note minimum"
          />
          <input
            type="range" min={0} max={scaleMax} step={0.5}
            value={max}
            onChange={e => onMaxChange(Number(e.target.value))}
            aria-label="Note maximum"
          />
        </div>

        <button
          disabled={!dirty || saving}
          onClick={save}
          className={`px-4 py-2 rounded-xl font-semibold self-start ${
            dirty && !saving ? 'bg-blue-500 text-white hover:bg-blue-600' : 'bg-gray-100 text-gray-300'
          }`}
        >
          {saving ? 'Enregistrement…' : 'Enregistrer'}
        </button>
      </div>
    </section>
  )
}
