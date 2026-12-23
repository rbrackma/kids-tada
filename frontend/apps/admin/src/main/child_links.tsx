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

export function ChildLinks({ provider, service, children, onChanged }: {
  provider: LinkProvider; service: string; children: ChildSummary[]; onChanged: () => void
}) {
  const t = useT()
  const [data, setData] = useState<Links | null>(null)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<'saved' | 'failed' | 'busy' | null>(null)

  const load = useCallback(() => { fetchLinks(provider).then(setData).catch(() => setData(null)) }, [provider])
  useEffect(load, [load])

  if (!data || !data.accounts || children.length === 0) return null
  const accounts = data.accounts
  const linked = children.filter(c => data.links[c.id])

  const choose = async (childId: string, accountId: string) => {
    setBusy(true); setResult(null)
    try {
      const res = await fetch(`${API}/admin/child-links/${provider}/${childId}`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ account_id: accountId || null }),
      })
      // 422: the module refuses while today's extra time is still to be taken back.
      setResult(res.ok ? 'saved' : res.status === 422 ? 'busy' : 'failed')
      if (res.ok) { load(); onChanged() }
    } catch {
      setResult('failed')
    } finally {
      setBusy(false)
    }
  }

  const form = (
    <div className="flex flex-col gap-3 text-sm">
      <p>{t('childLinks.help', { service })}</p>
      {children.map(c => {
        const mine = data.links[c.id] ?? ''
        const others = Object.entries(data.links).filter(([id]) => id !== c.id).map(([, account]) => account)
        const options = accounts.filter(a => a.id === mine || (a.child && !others.includes(a.id)))
        return (
          <Field key={c.id} label={c.name}>
            <select className="field" value={mine} disabled={busy} onChange={e => choose(c.id, e.target.value)}>
              <option value="">{t('childLinks.none')}</option>
              {mine && !accounts.some(a => a.id === mine) && <option value={mine}>{t('childLinks.account', { end: mine.slice(-4) })}</option>}
              {options.map(a => <option key={a.id} value={a.id}>{a.name || t('childLinks.account', { end: a.id.slice(-4) })}</option>)}
            </select>
          </Field>
        )
      })}
      {/* Steam gives numbers only: its public page says whose account it is. */}
      {provider === 'steam' && accounts.some(a => a.child) && (
        <p>
          {t('childLinks.whoIsWho')}{' '}
          {accounts.filter(a => a.child).map(a => (
            <a key={a.id} className="inline-flex items-center min-h-[2.75rem] mr-3 font-semibold text-blue-700 underline" href={`https://steamcommunity.com/profiles/${a.id}`} target="_blank" rel="noreferrer">
              …{a.id.slice(-4)} ↗
            </a>
          ))}
        </p>
      )}
      {!accounts.some(a => a.child) && <p className="font-semibold text-amber-800">{t('childLinks.noChildAccount', { service })}</p>}
      {result && <Note ok={result === 'saved'}>{t(result === 'saved' ? 'childLinks.saved' : result === 'busy' ? 'childLinks.busy' : 'common.failed')}</Note>}
    </div>
  )

  // Open while nobody is linked, because nothing works until then; a folded line afterwards.
  return (
    <div className="card mb-3">
      {linked.length === 0
        ? <><p className="mb-2 text-base font-bold">🔗 {t('childLinks.title')}</p>{form}</>
        : <RowFold title={<>🔗 {t('childLinks.title')}</>}>{form}</RowFold>}
    </div>
  )
}
