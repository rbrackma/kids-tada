import { type ReactNode, useEffect, useState } from 'react'
import { API, ChildSummary } from '../shared'
import { Field, Note } from '../ui'
import { useT, type T } from '../i18n'

// Which account at Steam, Family Safety or Family Link is which child's (ADR-0078). The module reads
// the family with the parent's sign-in, so there is nothing to look up or type: pick from a list.

export type Links = {
  links: Record<string, string>
  // null: the family can't be read now, because nobody is signed in or the service is silent.
  accounts: { id: string; name: string; child: boolean }[] | null
}
export type LinkProvider = 'steam' | 'family_safety' | 'family_link'

// null: the module is switched off, or older than this page.
export async function fetchLinks(provider: LinkProvider): Promise<Links | null> {
  const res = await fetch(`${API}/admin/child-links/${provider}`)
  if (res.status === 404) return null
  if (!res.ok) throw new Error(`links ${res.status}`)
  return res.json()
}

// Told to every page that shows links: Enfants and Écrans stay loaded side by side.
const CHANGED = 'kids-tada:child-links'
export function useLinksChanged(reload: () => void) {
  useEffect(() => {
    window.addEventListener(CHANGED, reload)
    return () => window.removeEventListener(CHANGED, reload)
  }, [reload])
}

export const SERVICES: Record<LinkProvider, { name: string; url: string; guide: string }> = {
  family_link: { name: 'Family Link', url: 'https://familylink.google.com', guide: 'enable-familylink.md' },
  steam: { name: 'Steam', url: 'https://store.steampowered.com/account/familymanagement', guide: 'set-up-steam-family.md' },
  family_safety: { name: 'Family Safety', url: 'https://family.microsoft.com', guide: 'enable-familysafety.md' },
}
const GUIDES = 'https://github.com/rbrackma/kids-tada/blob/main/docs/how-to/'

type Result = 'saved' | 'failed' | 'busy' | null

function useLink(provider: LinkProvider) {
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<Result>(null)
  const choose = async (childId: string, accountId: string | null) => {
    setBusy(true); setResult(null)
    try {
      const res = await fetch(`${API}/admin/child-links/${provider}/${childId}`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ account_id: accountId }),
      })
      // 422: the module refuses while today's extra time is still to be taken back.
      setResult(res.ok ? 'saved' : res.status === 422 ? 'busy' : 'failed')
      if (res.ok) window.dispatchEvent(new Event(CHANGED))
    } catch {
      setResult('failed')
    } finally {
      setBusy(false)
    }
  }
  return { busy, result, choose }
}

function ResultNote({ result }: { result: Result }) {
  const t = useT()
  return result && <Note ok={result === 'saved'}>{t(result === 'saved' ? 'childLinks.saved' : result === 'busy' ? 'childLinks.busy' : 'common.failed')}</Note>
}

function freeAccounts(data: Links) {
  const taken = Object.values(data.links)
  return (data.accounts ?? []).filter(a => a.child && !taken.includes(a.id))
}

const accountName = (a: { id: string; name: string }, t: T) => a.name || t('childLinks.account', { end: a.id.slice(-4) })

function Unreadable({ service, onRetry }: { service: string; onRetry: () => void }) {
  const t = useT()
  return (
    <div className="flex flex-col gap-3">
      <p>⚠️ {t('childLinks.unreadable', { service })}</p>
      <button type="button" className="btn btn-soft" onClick={onRetry}>↻ {t('childLinks.retry')}</button>
    </div>
  )
}

function Step({ n, state, title, children }: { n: number; state: 'done' | 'now' | 'later'; title: string; children?: ReactNode }) {
  return (
    <li className="flex gap-3" aria-current={state === 'now' ? 'step' : undefined}>
      <span aria-hidden="true" className={`w-8 h-8 shrink-0 rounded-full grid place-items-center font-bold ${
        state === 'done' ? 'bg-green-100 text-green-900' : state === 'now' ? 'bg-indigo-600 text-white' : 'bg-gray-200 text-gray-700'
      }`}>{state === 'done' ? '✓' : n}</span>
      <div className="flex-1 min-w-0 pt-1 flex flex-col gap-3">
        <p className={state === 'later' ? 'text-gray-600' : 'font-semibold'}>{title}</p>
        {state === 'now' && children}
      </div>
    </li>
  )
}

// A child without an account: what to do, in order, with only the step to do now opened.
// 1. the parent account, 2. the child in the parent's family there, 3. which account is theirs.
export function LinkGuide({ provider, child, siblings, connected, data, onRetry }: {
  provider: LinkProvider; child: ChildSummary; siblings: ChildSummary[]
  connected: boolean; data: Links | null // null: being read
  onRetry: () => void
}) {
  const t = useT()
  const { busy, result, choose } = useLink(provider)
  const { name: service, url, guide } = SERVICES[provider]
  const names = { name: child.name, service }
  const free = data ? freeAccounts(data) : []
  const now = !connected ? 1 : free.length === 0 ? 2 : 3
  const state = (n: number) => (n < now ? 'done' : n === now ? 'now' : 'later')
  const taken = (data?.accounts ?? []).filter(a => a.child && !free.includes(a))
  return (
    <div className="card mb-3 flex flex-col gap-4 text-sm">
      <div>
        <h3 className="text-base font-bold" style={{ color: child.color }}>{child.name}</h3>
        <p>{t('linkGuide.intro', names)}</p>
      </div>
      <ol className="flex flex-col gap-4">
        <Step n={1} state={state(1)} title={t(connected ? 'linkGuide.parentDone' : 'linkGuide.parent', names)}>
          <p>{t('linkGuide.parentHow')}</p>
        </Step>
        <Step n={2} state={state(2)} title={t(now === 3 ? 'linkGuide.familyDone' : 'linkGuide.family', names)}>
          {!data ? <p>⏳ {t('common.loading')}</p> : !data.accounts ? <Unreadable service={service} onRetry={onRetry} /> : (
            <>
              <p>{t('linkGuide.familyHow', names)}</p>
              <div className="flex flex-wrap gap-2">
                <a className="btn btn-main" href={url} target="_blank" rel="noreferrer">{t('childLinks.open', { service })} ↗</a>
                <button type="button" className="btn btn-soft" onClick={onRetry}>↻ {t('childLinks.retry')}</button>
              </div>
              <p className="text-gray-600">{t('linkGuide.wait')}</p>
            </>
          )}
        </Step>
        <Step n={3} state={state(3)} title={t('linkGuide.choose', names)}>
          {free.map(a => (
            <div key={a.id} className="flex gap-2">
              <button type="button" className="btn btn-main flex-1" disabled={busy} onClick={() => choose(child.id, a.id)}>🔗 {accountName(a, t)}</button>
              {/* Steam gives numbers only: its public page says whose account it is. */}
              {provider === 'steam' && (
                <a className="btn btn-soft" href={`https://steamcommunity.com/profiles/${a.id}`} target="_blank" rel="noreferrer">{t('childLinks.whose')} ↗</a>
              )}
            </div>
          ))}
          <p className="text-gray-600">{t('linkGuide.notThere', names)}</p>
          <button type="button" className="btn btn-soft self-start" onClick={onRetry}>↻ {t('childLinks.retry')}</button>
        </Step>
      </ol>
      <ResultNote result={result} />
      <div className="border-t border-gray-200 pt-3 flex flex-col gap-1 text-gray-600">
        {taken.length > 0 && (
          <p>
            {t('childLinks.taken')}{' '}
            {taken.map(a => {
              const owner = siblings.find(c => data?.links[c.id] === a.id)
              return owner ? `${accountName(a, t)} → ${owner.name}` : accountName(a, t)
            }).join(', ')}
          </p>
        )}
        <p>{t('linkGuide.oneParent', names)}</p>
        <a className="self-start inline-flex items-center min-h-[2.75rem] font-semibold text-blue-700 underline" href={GUIDES + guide} target="_blank" rel="noreferrer">📖 {t('modulePanel.guide')} ↗</a>
      </div>
    </div>
  )
}

// Under the parent account: every child's account in one list, to change or take away.
export function ChildAccounts({ provider, children, data, onRetry }: {
  provider: LinkProvider; children: ChildSummary[]; data: Links; onRetry: () => void
}) {
  const t = useT()
  const { busy, result, choose } = useLink(provider)
  const service = SERVICES[provider].name
  if (children.length === 0) return null
  if (!data.accounts) return <div className="card mb-3 text-sm"><Unreadable service={service} onRetry={onRetry} /></div>
  const accounts = data.accounts
  const free = freeAccounts(data)
  return (
    <div className="card mb-3 flex flex-col gap-3 text-sm">
      <p className="text-base font-bold">{t('childLinks.title')}</p>
      {children.map(c => {
        const mine = data.links[c.id] ?? ''
        return (
          <Field key={c.id} label={c.name}>
            <select className="field" value={mine} disabled={busy} onChange={e => choose(c.id, e.target.value || null)}>
              <option value="">{t('childLinks.none')}</option>
              {mine && !accounts.some(a => a.id === mine) && <option value={mine}>{t('childLinks.account', { end: mine.slice(-4) })}</option>}
              {accounts.filter(a => a.id === mine || free.includes(a)).map(a => <option key={a.id} value={a.id}>{accountName(a, t)}</option>)}
            </select>
          </Field>
        )
      })}
      <p className="text-gray-600">{t('childLinks.help', { service })}</p>
      <ResultNote result={result} />
    </div>
  )
}
