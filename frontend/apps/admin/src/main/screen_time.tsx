import { ReactNode, useCallback, useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { API, ChildSummary, sendDelete } from '../shared'
import { Check, Choice, DeleteButton, Field, Chevron, Fold, FoldedList, HistoryList, historyPage, type HistoryPage, IconButton, Note, Section } from '../ui'
import { useT, type T } from '../i18n'
import { PlayTodayOverview, placeIcon } from './play_today'
import type { Task } from './tasks'

// Screen-time rewards (ADR-0046, step 1). A rule says: when every task of one Google
// Tasks list (one kiosk section) is done today, the child earns N minutes in a provider
// (Google Family Link, Steam or Microsoft Family Safety) on a device, optionally on one app.
// Rules can be linked, so one finished list gives time in several of them at once (ADR-0066). The child
// claims it on the kiosk; a parent then gives the time by hand in that provider's app
// and ticks it here as granted.

// ─── Types and API ────────────────────────────────────────────────────────────

type TaskGroup = { id: string; label: string; title: string }

// GET /screen-time/providers — the systems time can be granted in (INCENTIVE_PROVIDERS).
// `catalog`: Admin can list the child's real devices/apps (Family Link only — a Steam
// reward is account-wide, ADR-0048, so there is nothing to pick).
type Provider = { id: string; label: string; target_label: string; item_label: string; automatic: boolean; catalog?: boolean
  // False: a parent manages it in its own app, so nothing is earned there (ADR-0070).
  managed?: boolean
}

// GET /children/{id}/screen-time/familylink-catalog — this child's real devices/apps,
// straight from Family Link, for the rule form's dropdowns (ADR-0046 follow-up).
type FamilyLinkDevice = { id: string; label: string }
type FamilyLinkApp = { package: string; label: string }

// A rule can require several lists at once (ADR-0046 follow-up) -- always at least one.
type TaskListRef = { id: string; label: string }

type Rule = {
  id: number; childId: string; provider: string; taskListId: string; taskListLabel: string
  taskLists: TaskListRef[]
  device: string; app: string | null; deviceId: string | null
  appChoices: FamilyLinkApp[]; offerWholeDevice: boolean
  minutes: number; active: boolean
  bundleId: string | null  // rules sharing it are one reward given in several places (ADR-0066)
}

type BackendRule = {
  id: number; child_id: string; provider: string; task_list_id: string; task_list_label: string
  task_lists: TaskListRef[]
  device: string; app: string | null; device_id: string | null
  app_choices: FamilyLinkApp[]; offer_whole_device: boolean
  minutes: number; active: boolean
  bundle_id?: string | null
}

// on_hold: the provider's module asked a parent to decide (Steam: no allowed hours today, ADR-0048).
type RewardStatus = 'pending' | 'claimed' | 'on_hold' | 'granted' | 'declined' | 'revoked'

type Reward = {
  id: number; childId: string; rewardDate: string; provider: string; taskListLabel: string
  taskLists: TaskListRef[]
  device: string; app: string | null; minutes: number; status: RewardStatus
  claimedAt: string | null; heldReason: string | null
}

type BackendReward = {
  id: number; child_id: string; reward_date: string; provider: string; task_list_label: string
  task_lists: TaskListRef[]
  device: string; app: string | null; minutes: number; status: RewardStatus
  claimed_at: string | null; held_reason?: string | null
}

function fromBackendRule(r: BackendRule): Rule {
  return {
    id: r.id, childId: r.child_id, provider: r.provider, taskListId: r.task_list_id, taskListLabel: r.task_list_label,
    taskLists: r.task_lists,
    device: r.device, app: r.app, deviceId: r.device_id,
    appChoices: r.app_choices, offerWholeDevice: r.offer_whole_device,
    minutes: r.minutes, active: r.active, bundleId: r.bundle_id ?? null,
  }
}

// What the rule-list row says a rule grants, e.g. "Minecraft, YouTube ou l'appareil".
function describeAppChoices(rule: Rule, t: T): string {
  if (rule.appChoices.length === 0) return rule.app ? `${t('screenTime.on', { what: rule.app })} · ` : ''
  const parts = rule.appChoices.map(a => a.label)
  if (rule.offerWholeDevice) parts.push(t('screenTime.wholeDevice'))
  return `${t('screenTime.on', { what: parts.join(` ${t('common.or')} `) })} · `
}

// "« Devoirs »" for a single-list rule/reward, "« Devoirs » + « Rangement »" for several.
function describeTaskLists(lists: TaskListRef[], fallbackLabel: string, t: T): string {
  const labels = lists.length > 1 ? lists.map(l => l.label) : [fallbackLabel]
  return labels.map(name => t('screenTime.quoted', { name })).join(' + ')
}

function fromBackendReward(r: BackendReward): Reward {
  return {
    id: r.id, childId: r.child_id, rewardDate: r.reward_date, provider: r.provider, taskListLabel: r.task_list_label,
    taskLists: r.task_lists,
    device: r.device, app: r.app, minutes: r.minutes, status: r.status, claimedAt: r.claimed_at,
    heldReason: r.held_reason ?? null,
  }
}

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API}${path}`)
  if (!res.ok) throw new Error(`GET ${path} failed: ${res.status}`)
  return res.json()
}

async function sendJson(path: string, method: string, body?: unknown): Promise<void> {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) {
    const detail = await res.json().then(d => d.detail).catch(() => null)
    throw new Error(typeof detail === 'string' ? detail : `${method} ${path} failed: ${res.status}`)
  }
}

export const SCREEN_TIME_MINUTE_OPTIONS = [10, 15, 20, 30, 45, 60, 90, 120]

function whatText(r: { minutes: number; app: string | null; device: string }, t: T): string {
  const what = r.app ? t('screenTime.onApp', { minutes: r.minutes, app: r.app }) : `${r.minutes} min`
  return `${what} · ${r.device}`
}

// What each provider calls a device and an app. A provider this Admin doesn't know yet keeps
// the names the backend gives it.
function targetLabel(provider: Provider | undefined, t: T): string {
  if (provider?.id === 'steam') return t('screenTime.account')
  if (provider?.id === 'family_safety') return t('screenTimeAlso.computer')
  return !provider || provider.id === 'family_link' ? t('screenTime.device') : provider.target_label
}
function itemLabel(provider: Provider | undefined, t: T): string {
  if (provider?.id === 'steam') return t('screenTime.game')
  return !provider || provider.id !== 'steam' ? t('screenTime.app') : provider.item_label
}

// ─── Manager ──────────────────────────────────────────────────────────────────

export type ScreenTimeRewards = ReturnType<typeof useScreenTimeRewards>

// The rewards and who they come from, shared by « Aujourd'hui » and « Temps d'écran ».
export function useScreenTimeRewards(pollMs: number) {
  const [rewards, setRewards] = useState<Reward[]>([])
  const [providers, setProviders] = useState<Provider[]>([])

  useEffect(() => {
    getJson<Provider[]>('/screen-time/providers').then(setProviders).catch(() => {})
  }, [])

  const refresh = useCallback(() => {
    getJson<BackendReward[]>('/screen-time/rewards').then(d => setRewards(d.map(fromBackendReward))).catch(() => {})
  }, [])
  useEffect(() => {
    refresh()
    const id = setInterval(refresh, pollMs)
    return () => clearInterval(id)
  }, [refresh, pollMs])

  const setManaged = useCallback(async (id: string, managed: boolean) => {
    await sendJson(`/screen-time/providers/${id}/managed`, 'PUT', { managed })
    setProviders(prev => prev.map(p => (p.id === id ? { ...p, managed } : p)))
    refresh()
  }, [refresh])

  return {
    rewards, providers, refresh, setManaged,
    toGrant: rewards.filter(isWaiting),
    providerLabel: (id: string) => providers.find(p => p.id === id)?.label ?? id,
  }
}

const handedBack = (providers: Provider[], id: string) => providers.find(p => p.id === id)?.managed === false

const isWaiting = (r: Reward) => r.status === 'claimed' || r.status === 'on_hold'

// What a parent has to settle: time a child asked for, with the buttons to give or refuse it.
export function ToGrant({ children, rewards }: { children: ChildSummary[]; rewards: ScreenTimeRewards }) {
  const t = useT()
  const [error, setError] = useState('')
  // `override` and `decline` are for a held reward (ADR-0048): grant anyway — the module opens
  // today's hours too — or refuse.
  const settle = (id: number, action: 'grant' | 'override' | 'decline') => {
    setError('')
    sendJson(`/screen-time/rewards/${id}/${action}`, 'POST').then(rewards.refresh).catch(e => setError(e.message))
  }
  return (
    <div className="flex flex-col gap-2">
      {error && <div className="card"><Note>{error}</Note></div>}
      {rewards.toGrant.map(r => {
        const child = children.find(c => c.id === r.childId)
        const provider = rewards.providerLabel(r.provider)
        // Handed back to its own app: the time is given there, by hand, whatever the module said.
        const away = handedBack(rewards.providers, r.provider)
        const held = r.status === 'on_hold' && !away
        return (
          <div key={r.id} className={`card flex flex-col gap-2 ring-amber-400 ${held ? 'ring-4' : 'ring-2'}`}>
            {held && <span className="chip self-start bg-amber-200 text-amber-950">{t('screenTime.decisionNeeded')}</span>}
            <p className="text-sm">
              <span className="font-bold" style={{ color: child?.color }}>{child?.name ?? r.childId}</span>
              {' · '}<span className="font-semibold">+{whatText(r, t)}</span> {t('screenTime.inProvider', { provider })}
            </p>
            <p className="text-xs text-gray-600">{describeTaskLists(r.taskLists, r.taskListLabel, t)} · <RewardDate iso={r.rewardDate} /></p>
            {away && <p className="text-sm text-amber-900">{t('managedBy.byHand', { provider })}</p>}
            {held && (
              <p className="text-sm text-amber-900">
                {r.heldReason === 'locked_by_parent' ? t('screenTimeAlso.locked')
                  : r.heldReason === 'not_playable_today' ? t('screenTime.notPlayable', { provider }) : t('screenTime.moduleAsks')}
                {' '}{t('screenTime.childSees')}
                {r.provider === 'family_safety' && ` ${t('screenTimeAlso.startsNow')}`}
              </p>
            )}
            {held ? (
              <div className="grid grid-cols-1 min-[420px]:grid-cols-2 gap-2">
                <button onClick={() => settle(r.id, 'override')} className="btn btn-good" title={t('screenTime.overrideHelp')}>✓ {t('screenTime.override')}</button>
                <button onClick={() => settle(r.id, 'decline')} className="btn btn-soft">✗ {t('screenTime.decline')}</button>
              </div>
            ) : (
              <div className={`grid gap-2 ${away ? 'grid-cols-2' : ''}`}>
                <button onClick={() => settle(r.id, 'grant')} className="btn btn-good" title={t('screenTime.grantedHelp', { provider })}>
                  ✓ {t('screenTime.granted')}
                </button>
                {away && <button onClick={() => settle(r.id, 'decline')} className="btn btn-soft">✗ {t('screenTime.decline')}</button>}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

function RewardDate({ iso }: { iso: string }) {
  const locale = useLocale()
  return <>{new Date(`${iso}T12:00:00`).toLocaleDateString(locale, { weekday: 'short', day: 'numeric', month: 'short' })}</>
}

async function fetchRewardHistory(beforeId: number | null, limit: number): Promise<HistoryPage<Reward>> {
  const res = await fetch(`${API}/screen-time/rewards?scope=history&limit=${limit}${beforeId === null ? '' : `&before_id=${beforeId}`}`)
  if (!res.ok) throw new Error(`GET screen-time history failed: ${res.status}`)
  return historyPage(res, ((await res.json()) as BackendReward[]).map(fromBackendReward))
}

function todayIso(): string {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export function ScreenTimeManager({ children, tasks, rewards, pollMs }: {
  children: ChildSummary[]; tasks: Task[]; rewards: ScreenTimeRewards; pollMs: number
}) {
  const t = useT()
  const [rules, setRules] = useState<Rule[]>([])
  const { providers, providerLabel } = rewards

  const refresh = useCallback(() => {
    getJson<BackendRule[]>('/screen-time/rules').then(d => setRules(d.map(fromBackendRule))).catch(() => {})
  }, [])
  useEffect(() => {
    refresh()
    const id = setInterval(refresh, pollMs)
    return () => clearInterval(id)
  }, [refresh, pollMs])

  const childOf = (id: string) => children.find(c => c.id === id)
  const today = rewards.rewards.filter(r => !isWaiting(r) && r.status !== 'revoked' && r.rewardDate === todayIso())

  const row = (r: Reward, remove?: ReactNode) => (
    <div className="card !py-3 flex items-start gap-2">
      <div className="flex-1 min-w-0">
        <p className="text-sm">
          <span className="font-bold" style={{ color: childOf(r.childId)?.color }}>{childOf(r.childId)?.name ?? r.childId}</span>
          {' · '}<span className="font-semibold">{whatText(r, t)}</span> · {providerLabel(r.provider)}
        </p>
        <p className="text-xs text-gray-600">
          <RewardDate iso={r.rewardDate} /> · {describeTaskLists(r.taskLists, r.taskListLabel, t)} · {statusText(r, t)}
        </p>
      </div>
      {remove}
    </div>
  )

  // A rule outlives a child taken out of .env: still listed, so that it can be deleted.
  const owners: RuleOwner[] = [
    ...children,
    ...[...new Set(rules.map(r => r.childId))].filter(id => !childOf(id)).map(id => ({ id, name: id, color: '#9ca3af' })),
  ]
  // Only once it is settled: until then the child can still ask for it.
  const removeToday = (r: Reward) => (r.status === 'granted' || r.status === 'declined') && (
    <DeleteButton onDelete={() => sendDelete(`/screen-time/rewards/${r.id}`).catch(() => {}).finally(rewards.refresh)} />
  )

  return (
    <>
      <Section icon="🔔" title={t('screenTime.toGrant')} count={rewards.toGrant.length}>
        {rewards.toGrant.length === 0
          ? <p className="card text-sm">✓ {t('screenTime.nothingToGrant')}</p>
          : <ToGrant children={children} rewards={rewards} />}
      </Section>

      <PlayTodayOverview
        children={children} tasks={tasks} managed={id => providers.find(p => p.id === id)?.managed !== false}
        reloadKey={[...providers.map(p => `${p.id}:${p.managed}`), ...rules.map(r => `${r.id}:${r.minutes}:${r.active}`), ...rewards.rewards.map(r => `${r.id}:${r.status}`)].join(',')}
      />

      <Section icon="🎯" title={t('screenTime.title')} help={t('screenTime.help')}>
        <p className="mb-3 text-sm text-white/90">{t('screenTime.lead')}</p>
        <div className="flex flex-col gap-2">
          {owners.flatMap(child => groupRules(rules.filter(r => r.childId === child.id)).map(parts => (
            <RuleCard
              key={parts[0].id} parts={parts} child={child} providers={providers}
              providerLabel={providerLabel} onChanged={refresh}
            />
          )))}
          <Fold title={`+ ${t('screenTime.newRule')}`}>
            <RuleForm children={children} providers={providers} onCreated={refresh} />
          </Fold>
        </div>
      </Section>

      <Section icon="🕘" title={t('screenTime.earned')}>
        {today.length === 0
          ? <p className="text-sm text-white/80">{t('screenTime.noneToday')}</p>
          : <div className="flex flex-col gap-2">{today.map(r => <div key={r.id}>{row(r, removeToday(r))}</div>)}</div>}
        {/* Before today: folded, 10 then 100 at a time (ADR-0053) */}
        <HistoryList<Reward>
          fetchPage={fetchRewardHistory} getId={r => r.id} renderItem={row}
          deleteOne={r => sendDelete(`/screen-time/rewards/${r.id}`)}
          deleteAll={() => sendDelete('/screen-time/rewards/history')}
          reloadKey={rewards.toGrant.map(r => r.id).join(',')}
        />
      </Section>
    </>
  )
}

function statusText(r: Reward, t: T): string {
  return t(`screenTime.status.${r.status === 'granted' || r.status === 'declined' || r.status === 'revoked' ? r.status : 'pending'}`)
}

// ─── One reward in several places (ADR-0066) ──────────────────────────────────

// Linked rules side by side, at the place of the first one.
function groupRules(rules: Rule[]): Rule[][] {
  const groups: Rule[][] = []
  for (const rule of rules) {
    const group = rule.bundleId === null ? undefined : groups.find(g => g[0].bundleId === rule.bundleId)
    if (group) group.push(rule)
    else groups.push([rule])
  }
  return groups
}

type Extra = { minutes: number; device: string }

// A starting name for the PC or the account; only a label, the module knows the real one.
const extraDevice = (p: Provider | undefined) => (p?.id === 'family_safety' ? 'PC' : p?.label ?? '')

// Where time can be given as well: every provider not used yet, except one with a catalog
// (Family Link), whose devices and apps are picked in the main part of the form.
function extraProviders(providers: Provider[], used: string[]): Provider[] {
  return providers.filter(p => !p.catalog && p.managed !== false && !used.includes(p.id))
}

function ExtraFields({ extra, label, onChange }: { extra: Extra; label: string; onChange: (e: Extra) => void }) {
  const t = useT()
  return (
    <div className="grid grid-cols-2 gap-2">
      <Field label={t('screenTimeAlso.minutes')}>
        <MinutesSelect value={extra.minutes} onChange={minutes => onChange({ ...extra, minutes })} />
      </Field>
      <Field label={label}>
        <input className="field" value={extra.device} maxLength={80} onChange={e => onChange({ ...extra, device: e.target.value })} />
      </Field>
    </div>
  )
}

function MinutesSelect({ value, onChange, label }: { value: number; onChange: (minutes: number) => void; label?: string }) {
  return (
    <select className="field" value={value} aria-label={label} onChange={e => onChange(Number(e.target.value))}>
      {[...new Set([...SCREEN_TIME_MINUTE_OPTIONS, value])].sort((a, b) => a - b).map(m => <option key={m} value={m}>{m} min</option>)}
    </select>
  )
}

// "+ Donner aussi dans…" under an existing rule.
function ExtendRule({ parts, providers, onChanged }: { parts: Rule[]; providers: Provider[]; onChanged: () => void }) {
  const t = useT()
  const [providerId, setProviderId] = useState('')
  const [extra, setExtra] = useState<Extra>({ minutes: parts[0].minutes, device: '' })
  const [error, setError] = useState('')
  const options = extraProviders(providers, parts.map(p => p.provider))
  if (options.length === 0) return null
  const provider = options.find(p => p.id === providerId)

  const add = () => {
    sendJson(`/screen-time/rules/${parts[0].id}/also`, 'POST', { provider: providerId, device: extra.device.trim(), minutes: extra.minutes })
      .then(() => { setError(''); setProviderId(''); onChanged() })
      .catch(e => setError(e.message))
  }

  return (
    <div className="border-t border-gray-200 pt-2 pb-1 flex flex-col gap-2">
      <select
        className="field !border-0 !bg-gray-100 font-semibold" value={provider ? providerId : ''}
        aria-label={t('screenTimeAlso.add')} onChange={e => {
          setProviderId(e.target.value)
          setExtra({ ...extra, device: extraDevice(options.find(p => p.id === e.target.value)) })
        }}
      >
        <option value="">+ {t('screenTimeAlso.add')}</option>
        {options.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
      </select>
      {provider && (
        <>
          <ExtraFields extra={extra} label={targetLabel(provider, t)} onChange={setExtra} />
          <button onClick={add} disabled={!extra.device.trim()} className="btn btn-main">{t('screenTimeAlso.confirm')}</button>
        </>
      )}
      {error && <Note>{error}</Note>}
    </div>
  )
}

// ─── New rule ─────────────────────────────────────────────────────────────────

function RuleForm({ children, providers, onCreated }: {
  children: ChildSummary[]; providers: Provider[]; onCreated: () => void
}) {
  const t = useT()
  const [providerId, setProviderId] = useState('')
  const [childId, setChildId] = useState(children[0]?.id ?? '')
  const [groups, setGroups] = useState<TaskGroup[] | null>(null)
  // Every task of every selected list must be done today to earn the reward (ADR-0046
  // follow-up) -- usually just one, keyed by id so toggling a checkbox is add/remove.
  const [selectedLists, setSelectedLists] = useState<Map<string, TaskGroup>>(new Map())
  const [devices, setDevices] = useState<FamilyLinkDevice[] | null>(null)
  const [apps, setApps] = useState<FamilyLinkApp[] | null>(null)
  const [device, setDevice] = useState('')
  const [app, setApp] = useState('')
  const [deviceId, setDeviceId] = useState('')
  // The menu the child will pick from at claim time (ADR-0046 follow-up) -- keyed by
  // package so toggling a checkbox is a simple add/remove.
  const [selectedApps, setSelectedApps] = useState<Map<string, FamilyLinkApp>>(new Map())
  const [offerWholeDevice, setOfferWholeDevice] = useState(false)
  const [minutes, setMinutes] = useState(20)
  // Other providers the same finished lists give time in, by provider id (ADR-0066).
  const [extras, setExtras] = useState<Record<string, Extra>>({})
  const [error, setError] = useState('')

  useEffect(() => {
    if (!childId && children.length > 0) setChildId(children[0].id)
  }, [children, childId])

  useEffect(() => {
    if (!providerId && providers.length > 0) setProviderId((providers.find(p => p.managed !== false) ?? providers[0]).id)
  }, [providers, providerId])
  const provider = providers.find(p => p.id === providerId)
  const extraOptions = extraProviders(providers, [providerId])
  const chosenExtras = extraOptions.filter(p => extras[p.id])
  const setExtra = (id: string, extra: Extra | null) => setExtras(prev => {
    const next = { ...prev }
    if (extra) next[id] = extra; else delete next[id]
    return next
  })

  // The child's own Google Tasks lists, every day's — a rule may target a Wednesday-only list.
  useEffect(() => {
    if (!childId) return
    setGroups(null)
    setSelectedLists(new Map())
    getJson<TaskGroup[]>(`/children/${childId}/task-groups`)
      .then(g => { setGroups(g); if (g[0]) setSelectedLists(new Map([[g[0].id, g[0]]])) })
      .catch(() => { setGroups([]); setError(t('screenTime.listsUnreadable')) })
  }, [childId])

  const toggleList = (g: TaskGroup) => {
    setSelectedLists(prev => {
      const next = new Map(prev)
      if (next.has(g.id)) next.delete(g.id); else next.set(g.id, g)
      return next
    })
  }

  // This child's real devices/apps, straight from Family Link, so a parent picks from
  // what's really on the account instead of typing a label that has to separately match
  // an .env entry (ADR-0046 follow-up). Only worth asking for a provider that has a
  // catalog at all (Family Link); any failure (module not configured/reachable) just falls back to the
  // free-text inputs below, same as before this existed.
  useEffect(() => {
    setDevices(null); setApps(null); setDeviceId(''); setSelectedApps(new Map()); setOfferWholeDevice(false)
    if (!childId || !provider?.catalog) return
    getJson<{ devices: FamilyLinkDevice[]; apps: FamilyLinkApp[] }>(`/children/${childId}/screen-time/familylink-catalog`)
      .then(c => {
        setDevices(c.devices)
        setApps(c.apps)
        if (c.devices[0]) { setDevice(c.devices[0].label); setDeviceId(c.devices[0].id) }
      })
      .catch(() => { setDevices([]); setApps([]) })
  }, [childId, provider?.catalog])

  const toggleApp = (a: FamilyLinkApp) => {
    setSelectedApps(prev => {
      const next = new Map(prev)
      if (next.has(a.package)) next.delete(a.package); else next.set(a.package, a)
      return next
    })
  }

  const submit = () => {
    if (!providerId) { setError(t('screenTime.chooseProvider')); return }
    if (selectedLists.size === 0) { setError(t('screenTime.chooseList')); return }
    if (!device.trim()) { setError(t('screenTime.missing', { label: targetLabel(provider, t) })); return }
    const missing = chosenExtras.find(p => !extras[p.id].device.trim())
    if (missing) { setError(t('screenTime.missing', { label: `${targetLabel(missing, t)} (${missing.label})` })); return }
    sendJson(`/children/${childId}/screen-time/rules`, 'POST', {
      provider: providerId, task_list_ids: [...selectedLists.keys()], device: device.trim(),
      app: (apps && apps.length > 0) ? null : (app.trim() || null), minutes,
      device_id: deviceId || null,
      app_choices: [...selectedApps.values()], offer_whole_device: offerWholeDevice,
      also: chosenExtras.map(p => ({ provider: p.id, device: extras[p.id].device.trim(), minutes: extras[p.id].minutes })),
    })
      .then(() => { setError(''); setExtras({}); setApp(''); setSelectedApps(new Map()); setOfferWholeDevice(false); onCreated() })
      .catch(e => setError(e.message))
  }

  return (
    <div className="card flex flex-col gap-4">
      <Choice
        options={children.map(c => ({ value: c.id, label: c.name, colour: c.color }))}
        value={childId} onChange={setChildId} label={t('common.who')}
      />

      <fieldset>
        <legend className="text-xs font-semibold text-gray-600">{t('screenTime.whenFinished')}</legend>
        {groups === null && <p className="text-sm text-gray-600">{t('common.loading')}</p>}
        {groups?.length === 0 && <p className="text-sm text-gray-600">{t('screenTime.noList')}</p>}
        {groups?.map(g => (
          <Check key={g.id} checked={selectedLists.has(g.id)} onChange={() => toggleList(g)}>
            {g.label}{g.title !== g.label && <span className="block text-xs text-gray-600">{g.title}</span>}
          </Check>
        ))}
      </fieldset>

      <div className="grid grid-cols-2 gap-2">
        <Field label={t('screenTime.earns')}>
          <MinutesSelect value={minutes} onChange={setMinutes} />
        </Field>
        <Field label={t('screenTime.provider')}>
          <select className="field" value={providerId} onChange={e => setProviderId(e.target.value)} disabled={providers.length === 0}>
            {providers.length === 0 && <option value="">{t('common.loading')}</option>}
            {providers.map(p => (
              <option key={p.id} value={p.id} disabled={p.managed === false}>{p.label}{p.managed === false && ` (${t('managedBy.rulePaused')})`}</option>
            ))}
          </select>
        </Field>
      </div>

      <Field label={targetLabel(provider, t)}>
        {devices && devices.length > 0 ? (
          <select
            className="field" value={deviceId}
            onChange={e => {
              const d = devices.find(d => d.id === e.target.value)
              setDeviceId(e.target.value); setDevice(d?.label ?? '')
            }}
          >
            {devices.map(d => <option key={d.id} value={d.id}>{d.label}</option>)}
          </select>
        ) : (
          <input className="field" value={device} onChange={e => setDevice(e.target.value)} maxLength={80} />
        )}
      </Field>

      {(!apps || apps.length === 0) ? (
        <Field label={t('screenTime.optional', { label: itemLabel(provider, t) })}>
          <input
            className="field" value={app} onChange={e => setApp(e.target.value)} maxLength={80}
            onKeyDown={e => e.key === 'Enter' && submit()}
          />
        </Field>
      ) : (
        <fieldset>
          <legend className="text-xs font-semibold text-gray-600">{t('screenTime.appsHelp')}</legend>
          <Check checked={offerWholeDevice} onChange={setOfferWholeDevice}>{t('screenTime.freeTime')}</Check>
          <FoldedList items={apps} visible={5} render={a => (
            <Check key={a.package} checked={selectedApps.has(a.package)} onChange={() => toggleApp(a)}>{a.label}</Check>
          )} />
        </fieldset>
      )}

      {extraOptions.length > 0 && (
        <fieldset className="flex flex-col gap-1">
          <legend className="text-xs font-semibold text-gray-600">🔗 {t('screenTimeAlso.intro')}</legend>
          {extraOptions.map(p => (
            <div key={p.id}>
              <Check checked={!!extras[p.id]} onChange={on => setExtra(p.id, on ? { minutes, device: extraDevice(p) } : null)}>{p.label}</Check>
              {extras[p.id] && <ExtraFields extra={extras[p.id]} label={targetLabel(p, t)} onChange={x => setExtra(p.id, x)} />}
            </div>
          ))}
          {!provider?.catalog && <p className="text-xs text-gray-600">{t('screenTimeAlso.catalogFirst')}</p>}
        </fieldset>
      )}

      {error && <Note>{error}</Note>}
      <button onClick={submit} className="btn btn-main">+ {t('common.add')}</button>
    </div>
  )
}

// ─── One rule ─────────────────────────────────────────────────────────────────

type RuleOwner = Pick<ChildSummary, 'id' | 'name' | 'color'>

// Closed, it reads as a sentence: who, whether it is on, which list, what it gives and where.
// Open, everything that can be done with it: minutes, pause, another place, delete.
function RuleCard({ parts, child, providers, providerLabel, onChanged }: {
  parts: Rule[]; child: RuleOwner; providers: Provider[]; providerLabel: (id: string) => string; onChanged: () => void
}) {
  const t = useT()
  const [open, setOpen] = useState(false)
  const [failed, setFailed] = useState(false)
  const [first] = parts
  const active = parts.some(p => p.active)
  // Switched on is not enough: nothing is earned in a system handed back to its own app.
  const earns = (p: Rule) => p.active && !handedBack(providers, p.provider)
  const on = parts.some(earns)
  const several = parts.length > 1

  const send = (requests: Promise<void>[]) => {
    setFailed(false)
    Promise.all(requests).catch(() => setFailed(true)).finally(onChanged)
  }
  const change = (rule: Rule, changes: Partial<Pick<Rule, 'minutes' | 'active'>>) =>
    sendJson(`/screen-time/rules/${rule.id}`, 'PUT', {
      device: rule.device, app: rule.app, device_id: rule.deviceId,
      app_choices: rule.appChoices, offer_whole_device: rule.offerWholeDevice,
      minutes: rule.minutes, active: rule.active, ...changes,
    })
  const remove = (rule: Rule) => sendJson(`/screen-time/rules/${rule.id}`, 'DELETE')

  return (
    <div className="card !p-0 overflow-hidden border-l-[6px]" style={{ borderColor: child.color }}>
      <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open} className="w-full px-4 py-3 flex flex-col gap-1.5 text-left">
        <span className="w-full flex items-center gap-2">
          <span className="flex-1 min-w-0 text-base font-bold">{child.name}</span>
          <span className={`chip ${on ? 'bg-green-100 text-green-900' : 'bg-gray-200 text-gray-800'}`}>
            {on ? `✓ ${t('screenTime.onNow')}` : `⏸ ${t('screenTime.off')}`}
          </span>
          <Chevron open={open} dark />
        </span>
        <span className={`text-sm ${on ? '' : 'text-gray-600'}`}>
          📋 {t('screenTime.ruleWhen', {
            count: Math.max(1, first.taskLists.length), lists: describeTaskLists(first.taskLists, first.taskListLabel, t),
          })}
        </span>
        {parts.map(p => (
          <span key={p.id} className={`text-sm font-semibold ${earns(p) ? '' : 'text-gray-600'}`}>
            → {t('screenTime.gives', { minutes: p.minutes })} · {placeIcon(p.provider)} {providerLabel(p.provider)}
            {handedBack(providers, p.provider) ? ` (${t('managedBy.rulePaused')})` : on && !p.active && ` (${t('screenTime.off')})`}
          </span>
        ))}
      </button>

      {open && (
        <div className="px-4 pb-3 flex flex-col gap-3">
          <div className="border-t border-gray-200 divide-y divide-gray-200">
            {parts.map(p => (
              <div key={p.id} className="py-3 flex flex-col gap-1.5">
                <p className="text-sm">
                  {placeIcon(p.provider)} <span className="font-semibold">{providerLabel(p.provider)}</span>
                  <span className="text-gray-600"> · {describeAppChoices(p, t)}{p.device}</span>
                </p>
                <div className="flex items-center gap-2">
                  <div className="flex-1 min-w-0">
                    <MinutesSelect value={p.minutes} label={`${t('screenTimeAlso.minutes')} ${providerLabel(p.provider)}`} onChange={minutes => send([change(p, { minutes })])} />
                  </div>
                  {several && (
                    <>
                      <IconButton label={t(p.active ? 'screenTime.pause' : 'screenTime.resume')} onClick={() => send([change(p, { active: !p.active })])}>
                        {p.active ? '⏸' : '▶'}
                      </IconButton>
                      <DeleteButton onDelete={() => send([remove(p)])} />
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
          {several && <p className="text-xs text-gray-600">🔗 {t('screenTimeAlso.linked')}</p>}
          <ExtendRule parts={parts} providers={providers} onChanged={onChanged} />
          {failed && <Note>{t('screenTime.changeFailed')}</Note>}
          <div className="flex gap-2">
            <button type="button" onClick={() => send(parts.map(p => change(p, { active: !active })))} className={`btn flex-1 ${active ? 'btn-soft' : 'btn-good'}`}>
              {active ? `⏸ ${t('screenTime.pause')}` : `▶ ${t('screenTime.resume')}`}
            </button>
            <DeleteButton onDelete={() => send(parts.map(remove))} question={t('screenTime.confirmDeleteRule')} />
          </div>
        </div>
      )}
    </div>
  )
}
