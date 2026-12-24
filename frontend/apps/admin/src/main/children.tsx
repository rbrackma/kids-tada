import { type FormEvent, ReactNode, useCallback, useEffect, useState } from 'react'
import { API } from '../shared'
import { Check, Field, Note, RowFold, Section, Switch } from '../ui'
import { SourceChoice } from './lists'
import { useT, type T } from '../i18n'
import { SERVICES, fetchLinks, useLinksChanged, type LinkProvider, type Links } from './child_links'
import { OwnScreen } from './own_screen'
import { SecretHelp } from '../SecretHelp'

// Admin → Système → Enfants (ADR-0078): who the children are. It used to be lines in .env and a
// restart; here a child is on the kiosk a minute after « Ajouter ». Under each child, the way to every
// account that is theirs: this page is where a parent starts.

const GUIDE = 'https://github.com/rbrackma/kids-tada/blob/main/docs/how-to/get-started.md#step-2--google-tasks-optional'
const COLOURS = ['#f6bf26', '#e11d74', '#2563eb', '#16a34a', '#ea580c', '#7c3aed', '#0891b2', '#dc2626']

type Child = { id: string; name: string; color: string; coin_pool: boolean; task_list_prefix: string; google_file: string }
type Household = { children: Child[]; removed: Child[]; google_tokens: string[]; deletion_only_on_nas?: boolean; hidden_from_main_screen?: string[]; addresses?: Record<string, string>; confirm_delays?: Record<string, ConfirmDelay> }
type ConfirmDelay = { enabled: boolean; seconds: number }
type Draft = Omit<Child, 'id'>

const ACCOUNTS: { provider: LinkProvider; icon: string; href: string }[] = [
  { provider: 'family_link', icon: '📱', href: '#family/screen/familylink' },
  { provider: 'family_safety', icon: '💻', href: '#family/screen/family-safety' },
  { provider: 'steam', icon: '🎮', href: '#family/screen/steam' },
]
// off: not switched on. unknown: on, but it can't say.
type AccountState = 'linked' | 'unlinked' | 'off' | 'unknown'

async function send(path: string, method: string, body?: unknown): Promise<Response> {
  const res = await fetch(`${API}/admin/household${path}`, {
    method, headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`household ${res.status}`)
  return res
}

export function ChildrenPage({ onChanged, noHero, onHero }: {
  onChanged: () => void
  noHero: string[] // children without the 🦸 button on the kiosk
  onHero: (childId: string, on: boolean) => Promise<unknown>
}) {
  const t = useT()
  const [data, setData] = useState<Household | null>(null)
  const [failed, setFailed] = useState(false)
  const [adding, setAdding] = useState(false)
  const [removing, setRemoving] = useState<string | null>(null)
  const [links, setLinks] = useState<Partial<Record<LinkProvider, Links | 'off'>>>({})

  const load = useCallback(() => {
    fetch(`${API}/admin/household/children`)
      .then(res => { if (!res.ok) throw new Error(`children ${res.status}`); return res.json() })
      .then(d => { setData(d); setFailed(false) })
      .catch(() => setFailed(true))
  }, [])
  useEffect(load, [load])
  const loadLinks = useCallback(() => {
    if (!window.location.hash.startsWith('#system/children')) return
    for (const { provider } of ACCOUNTS) {
      fetchLinks(provider).then(l => setLinks(all => ({ ...all, [provider]: l ?? 'off' }))).catch(() => {})
    }
  }, [])
  useEffect(() => {
    // When the page is looked at again, what was signed in to meanwhile on the other pages shows.
    loadLinks()
    window.addEventListener('hashchange', loadLinks)
    window.addEventListener('popstate', loadLinks)
    return () => { window.removeEventListener('hashchange', loadLinks); window.removeEventListener('popstate', loadLinks) }
  }, [loadLinks])
  useLinksChanged(loadLinks)

  const changed = () => { load(); onChanged() }
  const run = (action: Promise<unknown>) => action.then(changed).catch(() => setFailed(true))

  if (!data) return <p className="text-white/85">{t(failed ? 'common.failed' : 'common.loading')}</p>
  const first = data.children.length === 0
  return (
    <>
      <Section icon="👧" title={t('children.title')} help={t('children.help')}>
        <div className="flex flex-col gap-3">
          {data.children.map(c => (
            <div key={c.id} className="card" style={{ borderLeft: `8px solid ${c.color}` }}>
              <RowFold title={<span className="text-base">{c.name}</span>} action={(
                <button
                  type="button" aria-label={t('children.removeName', { name: c.name })} title={t('children.removeName', { name: c.name })} aria-expanded={removing === c.id}
                  onClick={() => setRemoving(id => (id === c.id ? null : c.id))}
                  className="shrink-0 w-11 h-11 rounded-xl bg-gray-100 text-gray-700"
                ><span aria-hidden="true">📦</span></button>
              )}>
                <ChildForm
                  key={JSON.stringify(c)} initial={c} tokens={data.google_tokens} siblings={data.children.filter(o => o.id !== c.id)} label={t('common.save')}
                  onSave={draft => send(`/children/${c.id}`, 'PUT', draft).then(changed)} onTokens={load}
                />
              </RowFold>
              {removing === c.id && (
                <RemoveChild child={c} onlyOnNas={!!data.deletion_only_on_nas} onRemoved={() => { setRemoving(null); changed() }} onCancel={() => setRemoving(null)} />
              )}
              <div className="border-t border-gray-200 py-2">
                <Switch
                  on={!data.hidden_from_main_screen?.includes(c.id)} title={`📺 ${t('children.mainScreen')}`}
                  text={t(data.hidden_from_main_screen?.includes(c.id) ? 'children.mainScreenOff' : 'children.mainScreenOn')}
                  onClick={() => run(send(`/children/${c.id}/main-screen`, 'PUT', { shown: !!data.hidden_from_main_screen?.includes(c.id) }))}
                />
                {data.addresses?.[c.id] && (
                  <OwnScreen name={c.name} address={data.addresses[c.id]} other={data.children.filter(o => o.id !== c.id).map(o => data.addresses?.[o.id])[0]} />
                )}
                {/* Also for a child who isn't on the main screen: the button is on their own one too. */}
                <Switch
                  on={!noHero.includes(c.id)} title={`🦸 ${t('subs.heroes')}`}
                  text={t(noHero.includes(c.id) ? 'children.heroOff' : 'children.heroOn')}
                  onClick={() => run(onHero(c.id, noHero.includes(c.id)))}
                />
                {data.confirm_delays?.[c.id] && (
                  <StrictMode wait={data.confirm_delays[c.id]} onSave={wait => run(send(`/children/${c.id}/confirm-delay`, 'PUT', wait))} />
                )}
              </div>
              <Accounts child={c} links={links} />
            </div>
          ))}
          {failed && <Note>{t('common.failed')}</Note>}
          {first || adding ? (
            <div className="card">
              <p className="mb-2 text-base font-bold">{t(first ? 'children.first' : 'children.new')}</p>
              <ChildForm
                initial={{ name: '', color: COLOURS.find(k => !data.children.some(c => c.color === k)) ?? COLOURS[0], coin_pool: false, task_list_prefix: '', google_file: '' }}
                tokens={data.google_tokens} siblings={data.children} label={t('children.add')} isNew onTokens={load}
                onSave={draft => send('/children', 'POST', draft).then(() => { setAdding(false); changed() })}
              />
            </div>
          ) : (
            <button type="button" className="btn btn-main" onClick={() => setAdding(true)}>➕ {t('children.new')}</button>
          )}
        </div>
      </Section>

      {data.removed.length > 0 && (
        <Section fold="children.removed" icon="📦" title={t('children.removed')} help={t('children.removedHelp')} count={data.removed.length}>
          <ul className="card flex flex-col gap-2">
            {data.removed.map(c => (
              <li key={c.id} className="flex items-center gap-2">
                <span className="flex-1 min-w-0 font-semibold">{c.name}</span>
                <button type="button" className="btn btn-soft" onClick={() => run(send(`/children/${c.id}/restore`, 'POST'))}>{t('children.restore')}</button>
              </li>
            ))}
          </ul>
        </Section>
      )}
    </>
  )
}

const WAITS = [5, 10, 15, 20, 30, 45, 60, 120]

// Strict mode (ADR-0010): on the kiosk, a task this child tapped can only be confirmed after a wait.
function StrictMode({ wait, onSave }: { wait: ConfirmDelay; onSave: (wait: ConfirmDelay) => void }) {
  const t = useT()
  return (
    <>
      <Switch
        on={wait.enabled} title={`⏳ ${t('children.strict')}`} text={t(wait.enabled ? 'children.strictOn' : 'children.strictOff')}
        onClick={() => onSave({ ...wait, enabled: !wait.enabled })}
      />
      {wait.enabled && (
        <Field label={t('children.strictWait')} className="pb-2">
          <select className="field" value={wait.seconds} onChange={e => onSave({ ...wait, seconds: Number(e.target.value) })}>
            {[...new Set([...WAITS, wait.seconds])].sort((a, b) => a - b).map(n => <option key={n} value={n}>{t('children.seconds', { count: n })}</option>)}
          </select>
        </Field>
      )}
    </>
  )
}

// Never one tap away: the child's name has to be typed. With CHILD_DELETION_ONLY_ON_NAS=true in .env,
// Admin can't do it at all (the backend refuses too) and says what to run on the NAS.
function RemoveChild({ child, onlyOnNas, onRemoved, onCancel }: { child: Child; onlyOnNas: boolean; onRemoved: () => void; onCancel: () => void }) {
  const t = useT()
  const [typed, setTyped] = useState('')
  const [state, setState] = useState<'idle' | 'busy' | 'failed'>('idle')
  const same = typed.trim().toLowerCase() === child.name.trim().toLowerCase()
  const command = `sudo sh scripts/remove-child.sh ${child.id}`
  const remove = (e: FormEvent) => {
    e.preventDefault()
    if (!same) return
    setState('busy')
    send(`/children/${child.id}`, 'DELETE', { name: typed }).then(onRemoved).catch(() => setState('failed'))
  }
  const cancel = <button type="button" className="btn btn-soft flex-1" onClick={onCancel}>{t('common.cancel')}</button>
  return (
    <div className="mb-3 rounded-xl border-2 border-amber-300 bg-amber-50 text-gray-900 px-3 py-3 text-sm">
      <p className="font-bold"><span aria-hidden="true">📦</span> {t('children.removeTitle', { name: child.name })}</p>
      <p className="mt-1">{t('children.removeKept', { name: child.name })}</p>
      {onlyOnNas ? (
        <div className="mt-3 flex flex-col gap-2">
          <p>🔒 {t('children.lockedText')}</p>
          <pre className="rounded-lg bg-white px-3 py-2 text-xs font-mono whitespace-pre-wrap break-all">{command}</pre>
          <p>{t('children.lockedAfter')}</p>
          <div className="flex">{cancel}</div>
        </div>
      ) : (
        <form className="mt-3 flex flex-col gap-3" onSubmit={remove}>
          <Field label={t('children.typeName', { name: child.name })}>
            <input className="field" value={typed} maxLength={100} autoComplete="off" onChange={e => setTyped(e.target.value)} />
          </Field>
          {state === 'failed' && <Note>{t('common.failed')}</Note>}
          <div className="flex gap-2">
            {cancel}
            <button type="submit" disabled={!same || state === 'busy'} className="btn btn-main flex-1">📦 {t('children.remove')}</button>
          </div>
        </form>
      )}
    </div>
  )
}

// One line per account, each a way to where it is set up, on this child: one without an account finds the
// steps to link it there. A module that is off leads to « Modules ».
function Accounts({ child, links }: { child: Child; links: Partial<Record<LinkProvider, Links | 'off'>> }) {
  const t = useT()
  const line = (key: string, href: string, icon: string, name: string, text: ReactNode) => (
    <li key={key}>
      <a href={href} className="flex items-center gap-2 min-h-[2.75rem] text-sm">
        <span aria-hidden="true">{icon}</span>
        <span className="flex-1 min-w-0 font-semibold">{name}</span>
        <span className="text-right text-gray-700">{text}</span>
        <span aria-hidden="true" className="text-lg text-gray-500">›</span>
      </a>
    </li>
  )
  return (
    <ul className="border-t border-gray-200 divide-y divide-gray-100">
      {line('lists', '#family/lists', '📋', t('subs.lists'), t('children.listsText'))}
      {line('school', `#homework/school/${child.id}`, '🏫', t('tabs.homework'), t('children.schoolText'))}
      {ACCOUNTS.map(({ provider, icon, href }) => {
        const name = SERVICES[provider].name
        const mine = links[provider]
        const s: AccountState = mine === undefined ? 'unknown' : mine === 'off' ? 'off' : mine.links[child.id] ? 'linked' : 'unlinked'
        return line(provider, s === 'off' ? '#system/modules' : `${href}/${child.id}`, icon, name, (
          <span className={s === 'linked' ? 'text-green-700' : s === 'unlinked' ? 'font-semibold text-amber-800' : undefined}>{s === 'linked' && '✓ '}{t(`children.account.${s}`)}</span>
        ))
      })}
    </ul>
  )
}

function ChildForm({ initial, tokens, siblings, label, isNew = false, onSave, onTokens }: {
  initial: Draft; tokens: string[]; siblings: Child[]; // the other children
  label: string; isNew?: boolean
  onSave: (draft: Draft) => Promise<unknown>; onTokens: () => void
}) {
  const t = useT()
  const [draft, setDraft] = useState<Draft>(() => ({
    name: initial.name, color: initial.color, coin_pool: initial.coin_pool,
    task_list_prefix: initial.task_list_prefix, google_file: initial.google_file,
  }))
  const [google, setGoogle] = useState(false) // a new child starts with Kids-TaDa's own lists
  const [state, setState] = useState<'idle' | 'busy' | 'failed'>('idle')
  const set = (change: Partial<Draft>) => setDraft(d => ({ ...d, ...change }))
  // A file name says nothing to a parent: a connection is named after who already uses it.
  const connectionName = (file: string) => {
    const users = siblings.filter(c => c.google_file === file).map(c => c.name)
    if (users.length > 0) return t('children.googleSameAs', { names: users.join(', ') })
    return file === initial.google_file ? t('children.googleOwn', { file }) : file
  }
  const files = draft.google_file && !tokens.includes(draft.google_file) ? [draft.google_file, ...tokens] : tokens

  const save = () => {
    setState('busy')
    onSave(draft).then(() => setState('idle')).catch(() => setState('failed'))
  }
  const googleFields = (
    <div className="flex flex-col gap-3 text-sm">
      <p>
        {t(isNew ? 'children.googleNew' : 'children.googleHelp')}{' '}
        <a href={GUIDE} target="_blank" rel="noreferrer" className="font-semibold text-blue-700 underline">{t('modulePanel.guide')} ↗</a>
      </p>
      <Field label={t('children.googleFile')}>
        <select className="field" value={draft.google_file} onChange={e => set({ google_file: e.target.value })}>
          <option value="">{t('children.googleNone')}</option>
          {files.map(f => <option key={f} value={f}>{connectionName(f)}</option>)}
        </select>
      </Field>
      {draft.google_file && <GoogleState file={draft.google_file} />}
      {files.length > 0 && <p className="text-xs text-gray-600">{t('children.googleShare')}</p>}
      <TokenUpload onSaved={file => { onTokens(); set({ google_file: file }) }} />
      <Field label={t('children.prefix')}>
        <input className="field" value={draft.task_list_prefix} maxLength={100} autoComplete="off" onChange={e => set({ task_list_prefix: e.target.value })} />
      </Field>
      <p className="text-xs text-gray-600">{t('children.prefixHelp', { name: draft.name || 'John' })}</p>
    </div>
  )
  return (
    <form className="flex flex-col gap-3" onSubmit={e => { e.preventDefault(); save() }}>
      <Field label={t('children.name')}>
        <input className="field" value={draft.name} maxLength={40} autoComplete="off" onChange={e => set({ name: e.target.value })} />
      </Field>
      {!isNew && draft.name.trim() !== initial.name && <p className="text-sm text-gray-700">📱 {t('children.renamed')}</p>}
      <div className="flex flex-col gap-1">
        <span className="text-xs font-semibold text-gray-600">{t('children.colour')}</span>
        <div role="group" aria-label={t('children.colour')} className="flex flex-wrap gap-2">
          {[...new Set([...COLOURS, initial.color])].map((colour, i) => (
            <button
              key={colour} type="button" aria-pressed={draft.color === colour} aria-label={t('children.colourNumber', { n: i + 1 })} onClick={() => set({ color: colour })}
              className={`w-11 h-11 rounded-full border-4 ${draft.color === colour ? 'border-gray-900' : 'border-white ring-1 ring-gray-300'}`} style={{ background: colour }}
            />
          ))}
        </div>
      </div>
      {(siblings.length > 0 || draft.coin_pool) && (
        <Check checked={draft.coin_pool} onChange={coin_pool => set({ coin_pool })}>
          <span className="block font-semibold">{t('children.pool')}</span>
          <span className="block text-xs text-gray-600">{t('children.poolHelp')}</span>
        </Check>
      )}
      {isNew ? (
        <>
          <SourceChoice
            label={t('children.lists')} value={google ? 'google' : 'builtin'}
            onChoose={s => { setGoogle(s === 'google'); set({ google_file: s === 'google' ? tokens[0] ?? '' : '', task_list_prefix: '' }) }}
          />
          {google ? googleFields : <p className="text-sm text-gray-700">{t('children.listsHere')}</p>}
        </>
      ) : (
        <RowFold title={<>☁️ {t('children.google')}</>} summary={draft.google_file ? '✓' : t('children.optional')}>{googleFields}</RowFold>
      )}
      <button type="submit" className="btn btn-main" disabled={state === 'busy' || draft.name.trim() === ''}>{state === 'busy' ? t('common.saving') : label}</button>
      {state === 'failed' && <Note>{t('common.failed')}</Note>}
    </form>
  )
}

// Asked when it is looked at: does Google still accept this connection?
function GoogleState({ file }: { file: string }) {
  const t = useT()
  const [state, setState] = useState<string | null>(null)
  useEffect(() => {
    let gone = false
    setState(null)
    fetch(`${API}/admin/household/google-check?file=${encodeURIComponent(file)}`)
      .then(res => { if (!res.ok) throw new Error(`google-check ${res.status}`); return res.json() })
      .then(d => { if (!gone) setState(d.state) })
      .catch(() => { if (!gone) setState('unknown') })
    return () => { gone = true }
  }, [file])
  if (state === null) return <p className="text-gray-600">⏳ {t('children.googleChecking')}</p>
  return <Note ok={state === 'ok'}>{googleText(state, t)}</Note>
}

function googleText(state: string, t: T): string {
  switch (state) {
    case 'ok': return `✓ ${t('children.googleWorks')}`
    case 'token_missing': return t('children.googleProblem.missing')
    case 'token_invalid': return t('children.googleProblem.refused')
    case 'api_disabled': return t('children.googleProblem.apiOff')
    case 'unreachable': return t('children.googleProblem.silent')
    case 'credentials_file': return t('children.googleProblem.wrongFile')
    case 'not_a_token': return t('children.notAToken')
    default: return t('common.failed')
  }
}

// The file made on a computer goes straight to the backend, which tries it with Google,
// encrypts it and never gives it back.
function TokenUpload({ onSaved }: { onSaved: (file: string) => void }) {
  const t = useT()
  const [result, setResult] = useState<string | null>(null)
  const upload = async (file: File | undefined) => {
    if (!file) return
    setResult('busy')
    try {
      const res = await fetch(`${API}/admin/household/google-token`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ content: await file.text() }),
      })
      if (res.status === 422 || res.status === 502) {
        const detail = (await res.json().catch(() => null))?.detail
        setResult(typeof detail === 'string' ? detail : 'failed')
        return
      }
      if (!res.ok) throw new Error(`token ${res.status}`)
      onSaved((await res.json()).google_file)
      setResult('saved')
    } catch {
      setResult('failed')
    }
  }
  return (
    <>
      <Field label={t('children.upload')}>
        <input type="file" accept=".json,application/json" className="field" onChange={e => { upload(e.target.files?.[0]); e.target.value = '' }} />
      </Field>
      {result === 'busy' && <p className="text-gray-600">⏳ {t('children.googleChecking')}</p>}
      {result && result !== 'busy' && <Note ok={result === 'saved'}>{result === 'saved' ? t('children.uploaded') : googleText(result, t)}</Note>}
      <SecretHelp what="google" />
    </>
  )
}
