import { useLocale } from '@kids-tada/i18n'
import { API, ChildSummary, useRewardUnitIcon } from '../shared'
import { useT, type T } from '../i18n'
import { Rich } from '../ui'

// Today's tasks and the Google Tasks list-title warnings — read from the main module's task endpoints.

// ─── Tasks (today) ────────────────────────────────────────────────────────────

export type Task = {
  id: string
  childId: string
  title: string
  startIso: string | null       // this task's own time, from its own title, or null
  sectionLabel: string | null   // the containing list's freetext label, or its raw title
  sectionId: string | null      // the containing list's own id — which section this task groups into
  completed: boolean
  completedAt: string | null
}

// A Google Tasks list whose title doesn't follow the "DAYCODE - Childname -
// Label" convention (ADR-0019) — still matched and shown (backward-compatible
// fallback matching), but flagged so a parent knows what to rename it to.
// `reason` is the backend's own French; `code` + `params` is the same thing to translate (ADR-0051).
export type ListIssue = {
  listTitle: string; reason: string; suggestion: string
  code: string; params: Record<string, string | number>
}

// GET /children/{id}/tasks response shape (see backend/app/schemas/__init__.py)
export type BackendTask = {
  id: string; summary: string; completed: boolean
  start_iso: string | null; section_label: string | null; section_id: string | null
}
export type BackendListIssue = {
  list_title: string; reason: string; suggestion: string
  code?: string; params?: Record<string, string | number> | null
}

export async function fetchTasksForChild(
  childId: string
): Promise<{
  tasks: Task[]; coins: number; coinsGainedToday: number; coinsLostToday: number
  listIssues: ListIssue[]
}> {
  const res = await fetch(`${API}/children/${childId}/tasks`)
  if (!res.ok) throw new Error(`GET tasks failed: ${res.status}`)
  const data: {
    tasks: BackendTask[]; coins: number
    coins_gained_today: number; coins_lost_today: number
    list_issues: BackendListIssue[]
  } = await res.json()
  return {
    tasks: data.tasks.map(t => ({
      id: t.id, childId, title: t.summary, startIso: t.start_iso,
      sectionLabel: t.section_label, sectionId: t.section_id,
      completed: t.completed, completedAt: null,
    })),
    coins: data.coins,
    coinsGainedToday: data.coins_gained_today,
    coinsLostToday: data.coins_lost_today,
    listIssues: data.list_issues.map(i => ({
      listTitle: i.list_title, reason: i.reason, suggestion: i.suggestion,
      code: i.code ?? '', params: i.params ?? {},
    })),
  }
}

export const TASKS_POLL_INTERVAL_MS = 60_000

// ─── Task sections (mirrors the kiosk's own grouping — frontend/apps/screen/src/App.tsx —
// so a parent can match this list up against what the kiosk currently shows) ───────
//
// A section is one Google Tasks list, keyed by its own id (not its label text,
// since two different lists — e.g. two different day-codes — can legitimately
// share the same freetext label). List scheduling itself carries no time of
// day any more (ADR-0019) — only a task's own title can, and that still sorts
// it within its section and shows as a badge.

export type TaskSection = { key: string; label: string; tasks: Task[] }

// Returns Infinity for anything that isn't a real "HH:MM" — sorts deterministically
// to the end instead of poisoning comparisons with NaN.
export function taskTimeToMinutes(hhmm: string): number {
  const match = /^(\d{2}):(\d{2})$/.exec(hhmm)
  if (!match) return Infinity
  return Number(match[1]) * 60 + Number(match[2])
}

export function buildTaskSections(tasks: Task[]): TaskSection[] {
  const byKey = new Map<string, TaskSection>()
  for (const t of tasks) {
    const key = t.sectionId ?? `label:${t.sectionLabel ?? ''}`
    if (!byKey.has(key)) byKey.set(key, { key, label: t.sectionLabel ?? '', tasks: [] })
    byKey.get(key)!.tasks.push(t)
  }

  // A task's own time (from its own title) still sorts it within its section.
  // Ties (the common case) fall back to alphabetical order by title, matching the kiosk.
  for (const section of byKey.values()) {
    section.tasks.sort((a, b) => {
      const am = a.startIso ? taskTimeToMinutes(a.startIso.slice(11, 16)) : Infinity
      const bm = b.startIso ? taskTimeToMinutes(b.startIso.slice(11, 16)) : Infinity
      if (am !== bm) return am - bm
      return a.title.localeCompare(b.title)
    })
  }

  return [...byKey.values()]
}

export function TodaysTasks({
  tasks,
  children,
  onUndo,
}: {
  tasks: Task[]
  children: ChildSummary[]
  onUndo: (task: Task) => void
}) {
  const t = useT()
  const locale = useLocale()
  const icon = useRewardUnitIcon()
  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">{t('tasks.title')}</h2>
      <div className="flex flex-col gap-4">
        {children.map(child => {
          const childTasks = tasks.filter(task => task.childId === child.id)
          if (childTasks.length === 0) return null
          const sections = buildTaskSections(childTasks)
          return (
            <div key={child.id} className="flex flex-col gap-2">
              <p className="text-xs font-bold uppercase tracking-wide" style={{ color: child.color }}>
                {child.name}
              </p>
              {sections.map(section => (
                <div key={section.key} className="flex flex-col gap-2">
                  {section.label && (
                    <div className="flex items-center gap-2 px-2 py-1 rounded-lg text-sm font-semibold bg-black/20 text-white/80">
                      <span>{section.label}</span>
                    </div>
                  )}
                  {section.tasks.map(task => {
                    const timeLabel = task.startIso
                      ? new Date(task.startIso).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })
                      : null
                    return (
                      <div
                        key={task.id}
                        className="flex items-center gap-2 bg-white/95 rounded-2xl px-4 py-3 shadow-md"
                      >
                        <span className="text-xl shrink-0">{task.completed ? '✅' : '⬜'}</span>
                        <span className={`flex-1 text-sm ${task.completed ? 'line-through text-gray-500' : 'text-gray-900'}`}>
                          {task.title}
                        </span>
                        {timeLabel && (
                          <span className="text-sm font-bold text-orange-700 shrink-0">{timeLabel}</span>
                        )}
                        {task.completed && (
                          <span className="text-xs text-green-600 font-medium shrink-0">+1 {icon}</span>
                        )}
                        {task.completed ? (
                          <button
                            onClick={() => onUndo(task)}
                            className="text-xs px-3 py-1 rounded-lg bg-amber-100 text-amber-700 hover:bg-amber-200 font-semibold transition-colors shrink-0"
                            title={t('tasks.undoHelp')}
                          >
                            ↩ {t('common.undo')}
                          </button>
                        ) : (
                          <span className="text-xs text-gray-400 italic shrink-0">{t('common.waiting')}</span>
                        )}
                      </div>
                    )
                  })}
                </div>
              ))}
            </div>
          )
        })}
      </div>
    </section>
  )
}

// ─── Task-list compliance banner (ADR-0019) ────────────────────────────────────
//
// Explicit, top-of-page: which Google Tasks list is wrong, why, and exactly
// what to rename it to. Non-compliant lists still work (backward-compatible
// fallback matching) — this is a nudge, not an outage.

const ISSUE_CODES = ['old_time_format', 'day_code_length', 'day_code_letters', 'no_day_code'] as const

// An older backend sends no code: its own sentence then, in French.
function issueReason(issue: ListIssue, t: T): string {
  const code = ISSUE_CODES.find(c => c === issue.code)
  return code ? t(`tasks.compliance.reason.${code}`, issue.params) : issue.reason
}

export function ListComplianceBanner({ children, issuesByChild }: {
  children: ChildSummary[]
  issuesByChild: Record<string, ListIssue[]>
}) {
  const t = useT()
  const entries = children
    .map(child => ({ child, issues: issuesByChild[child.id] ?? [] }))
    .filter(e => e.issues.length > 0)
  if (entries.length === 0) return null

  return (
    <div className="mb-6 rounded-2xl p-4 shadow bg-amber-50 border-2 border-amber-400 flex flex-col gap-3">
      <h2 className="text-base font-bold text-amber-900">
        ⚠️ {t('tasks.compliance.title')}
      </h2>
      <p className="text-xs text-amber-800">
        <Rich
          text={t('tasks.compliance.help')}
          nodes={{
            format: <code className="bg-amber-100 px-1 rounded">{t('tasks.compliance.format')}</code>,
            example: <code className="bg-amber-100 px-1 rounded">{t('tasks.compliance.example')}</code>,
            dash: <code className="bg-amber-100 px-1 rounded">-</code>,
          }}
        />
      </p>
      <div className="flex flex-col gap-3">
        {entries.map(({ child, issues }) => (
          <div key={child.id} className="flex flex-col gap-2">
            <p className="text-xs font-bold uppercase tracking-wide" style={{ color: child.color }}>
              {child.name}
            </p>
            {issues.map((issue, i) => (
              <div key={i} className="bg-white rounded-xl px-3 py-2 text-xs flex flex-col gap-1">
                <div>
                  {t('tasks.compliance.current')} <code className="bg-gray-100 px-1 rounded">{issue.listTitle}</code>
                </div>
                <div className="text-amber-800">{issueReason(issue, t)}</div>
                <div>
                  {t('tasks.compliance.renameTo')}{' '}
                  <code className="bg-green-100 px-1 rounded font-semibold">{issue.suggestion}</code>
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  )
}
