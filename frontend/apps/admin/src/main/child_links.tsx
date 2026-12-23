import { useCallback, useEffect, useState } from 'react'
import { API, ChildSummary } from '../shared'
import { Field, Note, RowFold } from '../ui'
import { useT } from '../i18n'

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

export function freeAccounts(data: Links) {
  const taken = Object.values(data.links)
  return (data.accounts ?? []).filter(a => a.child && !taken.includes(a.id))
}

// One child without an account yet: tap theirs. When the family has none left for them, what to do
// about it, because a missing choice explains nothing.
export function LinkChild({ provider, child, siblings, data, onRetry }: {
  provider: LinkProvider; child: { id: string; name: string }; siblings: { id: string; name: string }[]; data: Links; onRetry: () => void
}) {
  const t = useT()
  const { busy, result, choose } = useLink(provider)
  const { name: service, url, guide } = SERVICES[provider]
  const accountName = (a: { id: string; name: string }) => a.name || t('childLinks.account', { end: a.id.slice(-4) })
  const retry = <button type="button" className="btn btn-soft" onClick={onRetry}>↻ {t('childLinks.retry')}</button>

  if (!data.accounts) return <div className="flex flex-col gap-3 text-sm"><p>⚠️ {t('childLinks.unreadable', { service })}</p>{retry}</div>
  const free = freeAccounts(data)
  const taken = data.accounts.filter(a => a.child && !free.includes(a))
  return (
    <div className="flex flex-col gap-3 text-sm">
      {free.length > 0 ? (
        <>
          <p>{t('childLinks.which', { name: child.name, service })}</p>
          {free.map(a => (
            <div key={a.id} className="flex gap-2">
              <button type="button" className="btn btn-main flex-1" disabled={busy} onClick={() => choose(child.id, a.id)}>🔗 {accountName(a)}</button>
              {/* Steam gives numbers only: its public page says whose account it is. */}
              {provider === 'steam' && (
                <a className="btn btn-soft" href={`https://steamcommunity.com/profiles/${a.id}`} target="_blank" rel="noreferrer">{t('childLinks.whose')} ↗</a>
              )}
            </div>
          ))}
        </>
      ) : (
        <>
          <p className="font-semibold">{t('childLinks.noneFree', { name: child.name, service })}</p>
          <ol className="list-decimal ml-5 flex flex-col gap-1">
            <li>{t('childLinks.step1', { name: child.name, service })}</li>
            <li>{t('childLinks.step2', { name: child.name })}</li>
          </ol>
          <div className="flex flex-wrap gap-2">
            <a className="btn btn-main" href={url} target="_blank" rel="noreferrer">{t('childLinks.open', { service })} ↗</a>
            {retry}
          </div>
          <a className="inline-flex items-center min-h-[2.75rem] font-semibold text-blue-700 underline" href={GUIDES + guide} target="_blank" rel="noreferrer">📖 {t('modulePanel.guide')} ↗</a>
        </>
      )}
      {taken.length > 0 && (
        <p className="text-gray-600">
          {t('childLinks.taken')}{' '}
          {taken.map(a => {
            const owner = siblings.find(c => data.links[c.id] === a.id)
            return owner ? `${accountName(a)} → ${owner.name}` : accountName(a)
          }).join(', ')}
        </p>
      )}
      <p className="text-gray-600">{t('childLinks.childrenOnly', { service })}</p>
      <ResultNote result={result} />
    </div>
  )
}

// In a system's own section. A child without an account is said by name, first; the others are a
// folded line, to change them.
export function ChildLinks({ provider, children, onChanged }: {
  provider: LinkProvider; children: ChildSummary[]; onChanged: () => void
}) {
  const t = useT()
  const [data, setData] = useState<Links | null>(null)
  const { busy, result, choose } = useLink(provider)

  const load = useCallback(() => { fetchLinks(provider).then(setData).catch(() => setData({ links: {}, accounts: null })) }, [provider])
  useEffect(load, [load])
  const changed = useCallback(() => { load(); onChanged() }, [load, onChanged])
  useLinksChanged(changed)

  if (!data || children.length === 0) return null
  const service = SERVICES[provider].name
  if (!data.accounts) {
    return (
      <div className="card mb-3 flex flex-col gap-3 text-sm">
        <p>⚠️ {t('childLinks.unreadable', { service })}</p>
        <button type="button" className="btn btn-soft" onClick={load}>↻ {t('childLinks.retry')}</button>
      </div>
    )
  }
  const accounts = data.accounts
  const linked = children.filter(c => data.links[c.id])
  const free = freeAccounts(data)
  return (
    <>
      {children.filter(c => !data.links[c.id]).map(c => (
        <div key={c.id} className="card !py-1.5 mb-3 border-l-8" style={{ borderLeftColor: c.color }}>
          <RowFold
            defaultOpen={free.length > 0} title={<span className="text-base">🔗 {c.name}</span>}
            summary={<span className="font-semibold text-amber-800">{t('children.account.unlinked')}</span>}
          >
            <LinkChild provider={provider} child={c} siblings={children} data={data} onRetry={load} />
          </RowFold>
        </div>
      ))}
      {linked.length > 0 && (
        <div className="card !py-1.5 mb-3">
          <RowFold title={<>🔗 {t('childLinks.title')}</>}>
            <div className="flex flex-col gap-3 text-sm">
              {linked.map(c => {
                const mine = data.links[c.id]
                const options = accounts.filter(a => a.id === mine || free.includes(a))
                return (
                  <Field key={c.id} label={c.name}>
                    <select className="field" value={mine} disabled={busy} onChange={e => choose(c.id, e.target.value || null)}>
                      <option value="">{t('childLinks.none')}</option>
                      {!accounts.some(a => a.id === mine) && <option value={mine}>{t('childLinks.account', { end: mine.slice(-4) })}</option>}
                      {options.map(a => <option key={a.id} value={a.id}>{a.name || t('childLinks.account', { end: a.id.slice(-4) })}</option>)}
                    </select>
                  </Field>
                )
              })}
              <p className="text-gray-600">{t('childLinks.help', { service })}</p>
              <ResultNote result={result} />
            </div>
          </RowFold>
        </div>
      )}
    </>
  )
}
