import { useCallback, useEffect, useState } from 'react'
import { API, ChildSummary } from '../shared'
import { useT, type T } from '../i18n'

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
type Provider = { id: string; label: string; target_label: string; item_label: string; automatic: boolean; catalog?: boolean }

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

export function ScreenTimeManager({ children, pollMs }: { children: ChildSummary[]; pollMs: number }) {
  const t = useT()
  const [rules, setRules] = useState<Rule[]>([])
  const [rewards, setRewards] = useState<Reward[]>([])
  const [providers, setProviders] = useState<Provider[]>([])

  useEffect(() => {
    getJson<Provider[]>('/screen-time/providers').then(setProviders).catch(() => {})
  }, [])
  const providerLabel = (id: string) => providers.find(p => p.id === id)?.label ?? id

  const refresh = useCallback(() => {
    getJson<BackendRule[]>('/screen-time/rules').then(d => setRules(d.map(fromBackendRule))).catch(() => {})
    getJson<BackendReward[]>('/screen-time/rewards').then(d => setRewards(d.map(fromBackendReward))).catch(() => {})
  }, [])

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, pollMs)
    return () => clearInterval(id)
  }, [refresh, pollMs])

  const toGrant = rewards.filter(r => r.status === 'claimed' || r.status === 'on_hold')
  const others = rewards.filter(r => r.status !== 'claimed' && r.status !== 'on_hold' && r.status !== 'revoked')
  const [decisionError, setDecisionError] = useState('')
  const childOf = (id: string) => children.find(c => c.id === id)

  const grant = (id: number) => { sendJson(`/screen-time/rewards/${id}/grant`, 'POST').then(refresh).catch(() => {}) }
  // A held reward (ADR-0048): grant anyway -- the module opens today's hours too -- or refuse.
  const decide = (id: number, action: 'override' | 'decline') => {
    setDecisionError('')
    sendJson(`/screen-time/rewards/${id}/${action}`, 'POST').then(refresh).catch(e => setDecisionError(e.message))
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">📱 {t('screenTime.title')}</h2>
      <p className="text-xs text-white/50 mb-3">
        {t('screenTime.help')}
      </p>

      {/* To grant — the parent's to-do, shown first */}
      <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4">
        <h3 className="text-sm font-semibold text-gray-700 mb-2">
          {t('screenTime.toGrant')} {toGrant.length > 0 && <span className="ml-1 px-2 rounded-full bg-red-500 text-white text-xs">{toGrant.length}</span>}
        </h3>
        {toGrant.length === 0 ? (
          <p className="text-xs text-gray-400 italic">{t('screenTime.nothingToGrant')}</p>
        ) : (
          <div className="flex flex-col gap-2">
            {decisionError && <p className="text-red-500 text-xs">{decisionError}</p>}
            {toGrant.map(r => {
              const child = childOf(r.childId)
              if (r.status === 'on_hold') {
                return (
                  <div key={r.id} className="flex flex-col gap-1 rounded-xl border-2 border-amber-400 bg-amber-50 px-3 py-2">
                    <div className="flex items-center gap-3 flex-wrap">
                      <span className="text-xs px-2 rounded-full bg-amber-500 text-white font-semibold">{t('screenTime.decisionNeeded')}</span>
                      <span className="text-sm font-semibold" style={{ color: child?.color }}>{child?.name ?? r.childId}</span>
                      <span className="flex-1 text-sm text-gray-700">
                        +{whatText(r, t)} <span className="font-semibold">{t('screenTime.inProvider', { provider: providerLabel(r.provider) })}</span>
                        <span className="text-gray-400"> — {describeTaskLists(r.taskLists, r.taskListLabel, t)}, {r.rewardDate}</span>
                      </span>
                    </div>
                    <p className="text-xs text-amber-800">
                      {r.heldReason === 'locked_by_parent' ? t('screenTimeAlso.locked') : r.heldReason === 'not_playable_today'
                        ? t('screenTime.notPlayable', { provider: providerLabel(r.provider) })
                        : t('screenTime.moduleAsks')}
                      {' '}{t('screenTime.childSees')}
                      {r.provider === 'family_safety' && ` ${t('screenTimeAlso.startsNow')}`}
                    </p>
                    <div className="flex gap-2 flex-wrap">
                      <button
                        onClick={() => decide(r.id, 'override')}
                        className="text-xs px-3 py-1 rounded-lg bg-green-500 text-white hover:bg-green-600 font-semibold"
                        title={t('screenTime.overrideHelp')}
                      >
                        ✓ {t('screenTime.override')}
                      </button>
                      <button
                        onClick={() => decide(r.id, 'decline')}
                        className="text-xs px-3 py-1 rounded-lg bg-gray-200 text-gray-700 hover:bg-gray-300 font-semibold"
                      >
                        ✗ {t('screenTime.decline')}
                      </button>
                    </div>
                  </div>
                )
              }
              return (
                <div key={r.id} className="flex items-center gap-3 flex-wrap">
                  <span className="text-sm font-semibold" style={{ color: child?.color }}>{child?.name ?? r.childId}</span>
                  <span className="flex-1 text-sm text-gray-700">
                    +{whatText(r, t)} <span className="font-semibold">{t('screenTime.inProvider', { provider: providerLabel(r.provider) })}</span>
                    <span className="text-gray-400"> — {describeTaskLists(r.taskLists, r.taskListLabel, t)}, {r.rewardDate}</span>
                  </span>
                  <button
                    onClick={() => grant(r.id)}
                    className="text-xs px-3 py-1 rounded-lg bg-green-500 text-white hover:bg-green-600 font-semibold"
                    title={t('screenTime.grantedHelp', { provider: providerLabel(r.provider) })}
                  >
                    ✓ {t('screenTime.granted')}
                  </button>
                </div>
              )
            })}
          </div>
        )}
      </div>

      <RuleForm children={children} providers={providers} onCreated={refresh} />

      {rules.length > 0 && (
        <div className="flex flex-col gap-2 mb-4">
          {groupRules(rules).map(parts => (
            <div
              key={parts[0].id}
              className={parts.length > 1 ? 'rounded-2xl border-2 border-dashed border-white/40 p-2 flex flex-col gap-2' : 'flex flex-col gap-1'}
            >
              {parts.length > 1 && <p className="text-xs text-white/80 px-2">🔗 {t('screenTimeAlso.linked')}</p>}
              {parts.map(rule => (
                <RuleRow
                  key={rule.id} rule={rule} child={childOf(rule.childId)}
                  providerLabel={providerLabel(rule.provider)} onChanged={refresh}
                />
              ))}
              <ExtendRule parts={parts} providers={providers} onChanged={refresh} />
            </div>
          ))}
        </div>
      )}

      {others.length > 0 && (
        <details className="bg-white/10 rounded-2xl px-4 py-3 text-white/80">
          <summary className="text-sm cursor-pointer">{t('screenTime.history')}</summary>
          <div className="flex flex-col gap-1 mt-2">
            {others.map(r => (
              <div key={r.id} className="text-xs flex gap-2">
                <span className="w-24 shrink-0">{r.rewardDate}</span>
                <span className="w-20 shrink-0">{childOf(r.childId)?.name ?? r.childId}</span>
                <span className="flex-1">{whatText(r, t)} · {providerLabel(r.provider)} — {describeTaskLists(r.taskLists, r.taskListLabel, t)}</span>
                <span className="italic">{t(`screenTime.status.${r.status === 'granted' || r.status === 'declined' ? r.status : 'pending'}`)}</span>
              </div>
            ))}
          </div>
        </details>
      )}
    </section>
  )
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
  return providers.filter(p => !p.catalog && !used.includes(p.id))
}

function ExtraFields({ extra, label, onChange }: { extra: Extra; label: string; onChange: (e: Extra) => void }) {
  const t = useT()
  return (
    <>
      <select
        className="border rounded-lg px-2 py-1" value={extra.minutes} aria-label={t('screenTimeAlso.minutes')}
        onChange={e => onChange({ ...extra, minutes: Number(e.target.value) })}
      >
        {SCREEN_TIME_MINUTE_OPTIONS.map(m => <option key={m} value={m}>{m} min</option>)}
      </select>
      <input
        className="w-28 border rounded-lg px-2 py-1" value={extra.device} maxLength={80} aria-label={label} placeholder={label}
        onChange={e => onChange({ ...extra, device: e.target.value })}
      />
    </>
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
    <div className="flex flex-wrap items-center gap-2 px-2 text-xs text-white/80">
      <select
        className="rounded-lg px-2 py-1 bg-white/15 text-white [&>option]:text-gray-800" value={provider ? providerId : ''}
        aria-label={t('screenTimeAlso.add')} onChange={e => {
          setProviderId(e.target.value)
          setExtra({ ...extra, device: extraDevice(options.find(p => p.id === e.target.value)) })
        }}
      >
        <option value="">+ {t('screenTimeAlso.add')}</option>
        {options.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
      </select>
      {provider && (
        <span className="flex flex-wrap items-center gap-2 text-gray-800">
          <ExtraFields extra={extra} label={targetLabel(provider, t)} onChange={setExtra} />
          <button
            onClick={add} disabled={!extra.device.trim()}
            className="px-3 py-1 rounded-lg bg-purple-500 text-white font-semibold hover:bg-purple-600 disabled:opacity-50"
          >
            {t('screenTimeAlso.confirm')}
          </button>
        </span>
      )}
      {error && <span className="text-red-300">{error}</span>}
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
    if (!providerId && providers.length > 0) setProviderId(providers[0].id)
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
    <div className="bg-white rounded-2xl px-4 py-3 shadow flex flex-col gap-2 mb-4">
      <h3 className="text-sm font-semibold text-gray-700">{t('screenTime.newRule')}</h3>
      {error && <p className="text-red-500 text-xs">{error}</p>}
      <div className="flex gap-2 flex-wrap items-center text-sm">
        <span className="text-gray-500">{t('screenTime.provider')}</span>
        <select
          className="border rounded-lg px-2 py-2" value={providerId}
          onChange={e => setProviderId(e.target.value)} disabled={providers.length === 0}
        >
          {providers.length === 0 && <option value="">{t('common.loading')}</option>}
          {providers.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
      </div>
      <div className="flex gap-2 flex-wrap items-center text-sm">
        <span className="text-gray-500">{t('screenTime.when')}</span>
        <select className="border rounded-lg px-2 py-2" value={childId} onChange={e => setChildId(e.target.value)}>
          {children.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <span className="text-gray-500">{t('screenTime.finished', { count: Math.max(1, selectedLists.size) })}</span>
      </div>
      <div className="flex flex-col gap-1 border rounded-lg p-2">
        {groups === null && <span className="text-xs text-gray-400">{t('common.loading')}</span>}
        {groups?.length === 0 && <span className="text-xs text-gray-400">{t('screenTime.noList')}</span>}
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {groups?.map(g => (
            <label key={g.id} className="flex items-center gap-1 text-xs text-gray-700">
              <input type="checkbox" checked={selectedLists.has(g.id)} onChange={() => toggleList(g)} />
              {g.label} ({g.title})
            </label>
          ))}
        </div>
      </div>
      {extraOptions.length > 0 && (
        <div className="flex flex-col gap-1 border rounded-lg p-2 text-xs text-gray-700 order-last">
          <span className="text-gray-500">🔗 {t('screenTimeAlso.intro')}</span>
          {extraOptions.map(p => (
            <div key={p.id} className="flex flex-wrap items-center gap-2 min-h-8">
              <label className="flex items-center gap-1">
                <input
                  type="checkbox" checked={!!extras[p.id]}
                  onChange={e => setExtra(p.id, e.target.checked ? { minutes, device: extraDevice(p) } : null)}
                />
                {p.label}
              </label>
              {extras[p.id] && <ExtraFields extra={extras[p.id]} label={targetLabel(p, t)} onChange={x => setExtra(p.id, x)} />}
            </div>
          ))}
          {!provider?.catalog && <span className="text-gray-400">{t('screenTimeAlso.catalogFirst')}</span>}
        </div>
      )}
      <div className="flex gap-2 flex-wrap items-center text-sm">
        <span className="text-gray-500">{t('screenTime.earns')}</span>
        <select className="border rounded-lg px-2 py-2" value={minutes} onChange={e => setMinutes(Number(e.target.value))}>
          {SCREEN_TIME_MINUTE_OPTIONS.map(m => <option key={m} value={m}>{m} min</option>)}
        </select>
        <span className="text-gray-500">{t('screenTime.onDevice')}</span>
        {devices && devices.length > 0 ? (
          <select
            className="w-40 border rounded-lg px-2 py-2" value={deviceId}
            onChange={e => {
              const d = devices.find(d => d.id === e.target.value)
              setDeviceId(e.target.value); setDevice(d?.label ?? '')
            }}
          >
            {devices.map(d => <option key={d.id} value={d.id}>{d.label}</option>)}
          </select>
        ) : (
          <input
            className="w-32 border rounded-lg px-2 py-2" placeholder={targetLabel(provider, t)}
            value={device} onChange={e => setDevice(e.target.value)} maxLength={80}
          />
        )}
        {(!apps || apps.length === 0) && (
          <input
            className="flex-1 min-w-[10rem] border rounded-lg px-2 py-2"
            placeholder={t('screenTime.optional', { label: itemLabel(provider, t) })}
            value={app} onChange={e => setApp(e.target.value)} maxLength={80}
            onKeyDown={e => e.key === 'Enter' && submit()}
          />
        )}
        <button
          onClick={submit}
          className="px-4 py-2 bg-purple-500 text-white rounded-xl font-semibold hover:bg-purple-600 active:scale-95 transition-all"
        >
          + {t('common.add')}
        </button>
      </div>
      {apps && apps.length > 0 && (
        <div className="flex flex-col gap-1 border rounded-lg p-2">
          <span className="text-xs text-gray-500">
            {t('screenTime.appsHelp')}
          </span>
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {apps.map(a => (
              <label key={a.package} className="flex items-center gap-1 text-xs text-gray-700">
                <input type="checkbox" checked={selectedApps.has(a.package)} onChange={() => toggleApp(a)} />
                {a.label}
              </label>
            ))}
            <label className="flex items-center gap-1 text-xs text-gray-700">
              <input
                type="checkbox" checked={offerWholeDevice}
                onChange={e => setOfferWholeDevice(e.target.checked)}
              />
              {t('screenTime.freeTime')}
            </label>
          </div>
        </div>
      )}
    </div>
  )
}

// ─── One rule ─────────────────────────────────────────────────────────────────

function RuleRow({ rule, child, providerLabel, onChanged }: {
  rule: Rule; child?: ChildSummary; providerLabel: string; onChanged: () => void
}) {
  const t = useT()
  const update = (changes: Partial<Pick<Rule, 'minutes' | 'active'>>) => {
    sendJson(`/screen-time/rules/${rule.id}`, 'PUT', {
      device: rule.device, app: rule.app, device_id: rule.deviceId,
      app_choices: rule.appChoices, offer_whole_device: rule.offerWholeDevice,
      minutes: rule.minutes, active: rule.active, ...changes,
    }).then(onChanged).catch(() => {})
  }
  const remove = () => {
    if (!confirm(t('screenTime.confirmDeleteRule'))) return
    sendJson(`/screen-time/rules/${rule.id}`, 'DELETE').then(onChanged).catch(() => {})
  }

  return (
    <div className={`flex items-center gap-3 flex-wrap bg-white rounded-2xl px-4 py-3 shadow ${rule.active ? '' : 'opacity-50'}`}>
      <span className="text-sm font-semibold" style={{ color: child?.color }}>{child?.name ?? rule.childId}</span>
      <span className="flex-1 min-w-[10rem] text-sm text-gray-700">
        {t('screenTime.ruleDone', {
          count: Math.max(1, rule.taskLists.length), lists: describeTaskLists(rule.taskLists, rule.taskListLabel, t),
        })} → {describeAppChoices(rule, t)}{rule.device}
        <span className="text-gray-400"> · {providerLabel}</span>
      </span>
      <select
        className="border rounded-lg px-2 py-1 text-xs" value={rule.minutes}
        onChange={e => update({ minutes: Number(e.target.value) })}
      >
        {[...new Set([...SCREEN_TIME_MINUTE_OPTIONS, rule.minutes])].sort((a, b) => a - b)
          .map(m => <option key={m} value={m}>{m} min</option>)}
      </select>
      <label className="text-xs text-gray-500 flex items-center gap-1">
        <input type="checkbox" checked={rule.active} onChange={e => update({ active: e.target.checked })} />
        {t('screenTime.active')}
      </label>
      <button
        onClick={remove}
        className="text-xs px-3 py-1 rounded-lg bg-red-50 text-red-600 hover:bg-red-100 font-semibold"
      >
        ✕
      </button>
    </div>
  )
}
