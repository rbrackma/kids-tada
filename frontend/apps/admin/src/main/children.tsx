import { ReactNode, useCallback, useEffect, useState } from 'react'
import { API } from '../shared'
import { Check, DeleteButton, Field, Note, RowFold, Section } from '../ui'
import { useT } from '../i18n'
import { fetchLinks, type LinkProvider } from './child_links'

// Admin → Système → Enfants (ADR-0078): who the children are. It used to be lines in .env and a
// restart; here a child is on the kiosk a minute after « Ajouter ». Under each child, the way to every
// account that is theirs: this page is where a parent starts.

const GUIDE = 'https://github.com/rbrackma/kids-tada/blob/main/docs/how-to/get-started.md#step-2--google-tasks-optional'
const COLOURS = ['#f6bf26', '#e11d74', '#2563eb', '#16a34a', '#ea580c', '#7c3aed', '#0891b2', '#dc2626']

type Child = { id: string; name: string; color: string; coin_pool: boolean; task_list_prefix: string; google_file: string }
type Household = { children: Child[]; removed: Child[]; google_tokens: string[] }
type Draft = Omit<Child, 'id'>

const ACCOUNTS: { provider: LinkProvider; icon: string; name: string; href: string }[] = [
  { provider: 'family_link', icon: '📱', name: 'Family Link', href: '#family/screen/familylink' },
  { provider: 'steam', icon: '🎮', name: 'Steam', href: '#family/screen/steam' },
  { provider: 'family_safety', icon: '💻', name: 'Family Safety', href: '#family/screen/family-safety' },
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

export function ChildrenPage({ onChanged }: { onChanged: () => void }) {
  const t = useT()
  const [data, setData] = useState<Household | null>(null)
  const [failed, setFailed] = useState(false)
  const [adding, setAdding] = useState(false)
  const [links, setLinks] = useState<Partial<Record<LinkProvider, Record<string, string> | 'off'>>>({})

  const load = useCallback(() => {
    fetch(`${API}/admin/household/children`)
      .then(res => { if (!res.ok) throw new Error(`children ${res.status}`); return res.json() })
      .then(d => { setData(d); setFailed(false) })
      .catch(() => setFailed(true))
  }, [])
  useEffect(load, [load])
  useEffect(() => {
    // When the page is looked at again, the accounts linked meanwhile on the other pages show.
    const loadLinks = () => {
      if (!window.location.hash.startsWith('#system/children')) return
      for (const { provider } of ACCOUNTS) {
        fetchLinks(provider).then(l => setLinks(all => ({ ...all, [provider]: l ? l.links : 'off' }))).catch(() => {})
      }
    }
    loadLinks()
    window.addEventListener('hashchange', loadLinks)
    window.addEventListener('popstate', loadLinks)
    return () => { window.removeEventListener('hashchange', loadLinks); window.removeEventListener('popstate', loadLinks) }
  }, [])

  const changed = () => { load(); onChanged() }
  const run = (action: Promise<unknown>) => action.then(changed).catch(() => setFailed(true))
  const accountState = (provider: LinkProvider, childId: string): AccountState => {
    const mine = links[provider]
    if (mine === undefined) return 'unknown'
    return mine === 'off' ? 'off' : mine[childId] ? 'linked' : 'unlinked'
  }

  if (!data) return <p className="text-white/85">{t(failed ? 'common.failed' : 'common.loading')}</p>
  const first = data.children.length === 0
  return (
    <>
      <Section icon="👧" title={t('children.title')} help={t('children.help')}>
        <div className="flex flex-col gap-3">
          {data.children.map(c => (
            <div key={c.id} className="card" style={{ borderLeft: `8px solid ${c.color}` }}>
              <RowFold title={<span className="text-base">{c.name}</span>} action={<DeleteButton question={t('children.confirmRemove')} onDelete={() => run(send(`/children/${c.id}`, 'DELETE'))} />}>
                <ChildForm
                  key={JSON.stringify(c)} initial={c} tokens={data.google_tokens} siblings={data.children.length > 1} label={t('common.save')}
                  onSave={draft => send(`/children/${c.id}`, 'PUT', draft).then(changed)} onTokens={load}
                />
              </RowFold>
              <Accounts state={provider => accountState(provider, c.id)} />
            </div>
          ))}
          {failed && <Note>{t('common.failed')}</Note>}
          {first || adding ? (
            <div className="card">
              <p className="mb-2 text-base font-bold">{t(first ? 'children.first' : 'children.new')}</p>
              <ChildForm
                initial={{ name: '', color: COLOURS.find(k => !data.children.some(c => c.color === k)) ?? COLOURS[0], coin_pool: false, task_list_prefix: '', google_file: '' }}
                tokens={data.google_tokens} siblings={!first} label={t('children.add')} onTokens={load}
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

// One line per account, each a link to where it is set up. A module that is off leads to « Modules ».
function Accounts({ state }: { state: (provider: LinkProvider) => AccountState }) {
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
      {line('school', '#homework/school', '🏫', t('tabs.homework'), t('children.schoolText'))}
      {ACCOUNTS.map(({ provider, icon, name, href }) => {
        const s = state(provider)
        return line(provider, s === 'off' ? '#system/modules' : href, icon, name, (
          <span className={s === 'linked' ? 'text-green-700' : undefined}>{s === 'linked' && '✓ '}{t(`children.account.${s}`)}</span>
        ))
      })}
    </ul>
  )
}

function ChildForm({ initial, tokens, siblings, label, onSave, onTokens }: {
  initial: Draft; tokens: string[]; siblings: boolean; label: string
  onSave: (draft: Draft) => Promise<unknown>; onTokens: () => void
}) {
  const t = useT()
  const [draft, setDraft] = useState<Draft>(() => ({
    name: initial.name, color: initial.color, coin_pool: initial.coin_pool,
    task_list_prefix: initial.task_list_prefix, google_file: initial.google_file,
  }))
  const [state, setState] = useState<'idle' | 'busy' | 'failed'>('idle')
  const set = (change: Partial<Draft>) => setDraft(d => ({ ...d, ...change }))
  const files = draft.google_file && !tokens.includes(draft.google_file) ? [draft.google_file, ...tokens] : tokens

  const save = () => {
    setState('busy')
    onSave(draft).then(() => setState('idle')).catch(() => setState('failed'))
  }
  return (
    <form className="flex flex-col gap-3" onSubmit={e => { e.preventDefault(); save() }}>
      <Field label={t('children.name')}>
        <input className="field" value={draft.name} maxLength={40} autoComplete="off" onChange={e => set({ name: e.target.value })} />
      </Field>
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
      {(siblings || draft.coin_pool) && (
        <Check checked={draft.coin_pool} onChange={coin_pool => set({ coin_pool })}>
          <span className="block font-semibold">{t('children.pool')}</span>
          <span className="block text-xs text-gray-600">{t('children.poolHelp')}</span>
        </Check>
      )}
      <RowFold title={<>☁️ {t('children.google')}</>} summary={draft.google_file ? '✓' : t('children.optional')}>
        <div className="flex flex-col gap-3 text-sm">
          <p>
            {t('children.googleHelp')}{' '}
            <a href={GUIDE} target="_blank" rel="noreferrer" className="font-semibold text-blue-700 underline">{t('modulePanel.guide')} ↗</a>
          </p>
          <Field label={t('children.googleFile')}>
            <select className="field" value={draft.google_file} onChange={e => set({ google_file: e.target.value })}>
              <option value="">{t('children.googleNone')}</option>
              {files.map(f => <option key={f} value={f}>{f}</option>)}
            </select>
          </Field>
          <TokenUpload onSaved={file => { onTokens(); set({ google_file: file }) }} />
          <Field label={t('children.prefix')}>
            <input className="field" value={draft.task_list_prefix} maxLength={100} autoComplete="off" onChange={e => set({ task_list_prefix: e.target.value })} />
          </Field>
          <p className="text-xs text-gray-600">{t('children.prefixHelp', { name: draft.name || 'John' })}</p>
        </div>
      </RowFold>
      <button type="submit" className="btn btn-main" disabled={state === 'busy' || draft.name.trim() === ''}>{state === 'busy' ? t('common.saving') : label}</button>
      {state === 'failed' && <Note>{t('common.failed')}</Note>}
    </form>
  )
}

// The file made on a computer goes straight to the backend, which encrypts it and never gives it back.
function TokenUpload({ onSaved }: { onSaved: (file: string) => void }) {
  const t = useT()
  const [result, setResult] = useState<'saved' | 'not_a_token' | 'failed' | null>(null)
  const upload = async (file: File | undefined) => {
    if (!file) return
    setResult(null)
    try {
      const res = await fetch(`${API}/admin/household/google-token`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ content: await file.text() }),
      })
      if (res.status === 422) { setResult('not_a_token'); return }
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
      {result && <Note ok={result === 'saved'}>{t(result === 'failed' ? 'common.failed' : result === 'saved' ? 'children.uploaded' : 'children.notAToken')}</Note>}
    </>
  )
}
