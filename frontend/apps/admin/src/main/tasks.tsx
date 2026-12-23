import { useRef, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { API, ChildSummary } from '../shared'
import { useT, type T } from '../i18n'
import { ChildPicker, EVERYONE, Note, Rich, Section, useChildChoice, useOnShown } from '../ui'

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

type ListOfChild = { child_id: string; set_aside?: boolean; items?: unknown[] }

// No task to show for this child: because they have no list yet, because the lists are empty, or
// simply because none is for today. Each time, the way to their lists, where tasks are made.
function NoTask({ child, lists }: { child: ChildSummary; lists: ListOfChild[] | null }) {
  const t = useT()
  const mine = lists?.filter(l => l.child_id === child.id && !l.set_aside)
  const state = !mine ? 'notToday' : mine.length === 0 ? 'noList' : mine.every(l => !l.items?.length) ? 'emptyLists' : 'notToday'
  const start = state !== 'notToday'
  return (
    <div className="card flex flex-col gap-3">
      <p className={start ? 'text-base font-bold' : 'text-sm'}>
        {state === 'noList' ? t('tasks.empty.noList', { name: child.name }) : state === 'emptyLists' ? t('tasks.empty.emptyLists', { name: child.name }) : t('today.noTask')}
      </p>
      {start && <p className="text-sm">{t('tasks.empty.why')}</p>}
      <a href={`#family/lists/${child.id}`} className={`btn ${start ? 'btn-main' : 'btn-soft'}`}>
        📋 {t(state === 'noList' ? 'tasks.empty.create' : state === 'emptyLists' ? 'tasks.empty.fill' : 'tasks.empty.see')}
      </a>
    </div>
  )
}

export function TodaysTasks({
  tasks,
  children,
  loaded,
  onToggle,
  onRefresh,
}: {
  tasks: Task[]
  children: ChildSummary[]
  loaded: boolean
  // Ticks it, or takes the tick back. Fails when the backend didn't take it.
  onToggle: (task: Task) => Promise<void>
  onRefresh: () => void
}) {
  const t = useT()
  const locale = useLocale()
  const [busy, setBusy] = useState<string | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const [who, setWho] = useChildChoice('family/tasks', children)
  const [lists, setLists] = useState<ListOfChild[] | null>(null)
  const box = useRef<HTMLDivElement>(null)
  // This page stays loaded while a parent is in Listes: look again each time it is back on screen.
  useOnShown(box, shown => {
    if (!shown) return
    onRefresh()
    fetch(`${API}/admin/task-lists`)
      .then(res => { if (!res.ok) throw new Error(`GET task-lists failed: ${res.status}`); return res.json() })
      .then((d: { lists?: ListOfChild[] }) => setLists(d.lists ?? []))
      .catch(() => setLists(null))
  })
  const toggle = (task: Task) => {
    setBusy(task.id)
    setFailed(null)
    onToggle(task).catch(() => setFailed(task.id)).finally(() => setBusy(null))
  }
  return (
    <div ref={box}>
      {children.length > 1 && (
        <div className="mb-5"><ChildPicker children={children} value={who} onChange={setWho} everyone={{ id: EVERYONE, name: t('common.everyone') }} /></div>
      )}
      {children.filter(c => who === EVERYONE || c.id === who).map(child => {
        const childTasks = tasks.filter(task => task.childId === child.id)
        const done = childTasks.filter(task => task.completed).length
        return (
          <Section
            key={child.id}
            title={<span className="border-l-[6px] pl-2.5" style={{ borderColor: child.color }}>{child.name}</span>}
            aside={childTasks.length > 0 && <span className="text-sm text-white/85">{t('today.tasksDone', { done, total: childTasks.length })}</span>}
          >
            {childTasks.length === 0 && (loaded ? <NoTask child={child} lists={lists} /> : <p className="card text-sm">{t('common.loading')}</p>)}
            {childTasks.length > 0 && <div className="card !py-1">
              {buildTaskSections(childTasks).map(section => (
                <div key={section.key}>
                  {section.label && <h3 className="pt-3 pb-1 text-sm font-bold text-gray-700">{section.label}</h3>}
                  <ul className="divide-y divide-gray-200">
                    {section.tasks.map(task => (
                      <li key={task.id} className="flex flex-wrap items-center gap-x-2.5 min-h-[3rem] py-1">
                        <span className="text-xl shrink-0" role="img" aria-label={task.completed ? t('tasks.done') : t('common.waiting')}>
                          {task.completed ? '✅' : '⬜'}
                        </span>
                        <span className={`flex-1 min-w-0 text-sm ${task.completed ? 'line-through text-gray-600' : ''}`}>{task.title}</span>
                        {task.startIso && (
                          <span className="shrink-0 text-sm font-bold text-orange-800">
                            {new Date(task.startIso).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })}
                          </span>
                        )}
                        <button
                          onClick={() => toggle(task)} disabled={busy !== null} title={t(task.completed ? 'tasks.undoHelp' : 'tasks.tickHelp')}
                          aria-label={`${t(task.completed ? 'common.undo' : 'tasks.tick')} — ${task.title}`}
                          className={`btn shrink-0 !px-3 ${task.completed ? 'btn-softwarn' : 'btn-soft'}`}
                        >
                          {busy === task.id ? '…' : task.completed ? `↩ ${t('common.undo')}` : `✓ ${t('tasks.tick')}`}
                        </button>
                        {failed === task.id && <div className="w-full"><Note>{t('common.failed')}</Note></div>}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>}
          </Section>
        )
      })}
    </div>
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
    <details className="mb-5 rounded-2xl bg-amber-50 border-2 border-amber-400 px-4 text-amber-950">
      <summary className="py-2.5 flex items-center gap-2 cursor-pointer text-sm font-bold">
        <span className="flex-1">⚠️ {t('tasks.compliance.title')}</span><span aria-hidden="true">▾</span>
      </summary>
      <div className="pb-4 flex flex-col gap-3 text-sm">
        <p>
          <Rich
            text={t('tasks.compliance.help')}
            nodes={{
              format: <code className="bg-amber-200 px-1 rounded">{t('tasks.compliance.format')}</code>,
              example: <code className="bg-amber-200 px-1 rounded">{t('tasks.compliance.example')}</code>,
              dash: <code className="bg-amber-200 px-1 rounded">-</code>,
            }}
          />
        </p>
        {entries.map(({ child, issues }) => (
          <div key={child.id} className="flex flex-col gap-2">
            <p className="font-bold" style={{ color: child.color }}>{child.name}</p>
            {issues.map((issue, i) => (
              <div key={i} className="bg-white text-gray-900 rounded-xl px-3 py-2 flex flex-col gap-1">
                <p>{t('tasks.compliance.current')} <code className="bg-gray-100 px-1 rounded break-words">{issue.listTitle}</code></p>
                <p className="text-amber-900">{issueReason(issue, t)}</p>
                <p>{t('tasks.compliance.renameTo')} <code className="bg-green-100 px-1 rounded font-semibold break-words">{issue.suggestion}</code></p>
              </div>
            ))}
          </div>
        ))}
      </div>
    </details>
  )
}
