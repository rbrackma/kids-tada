import { useEffect, useState } from 'react'
import { ChildSummary } from '../shared'
import { useT } from '../i18n'
import { call, ChildPlaytime, HttpError, PlaytimeService } from './steam'

// Windows time, managed from Admin (ADR-0066): the limits of Microsoft Family Safety's
// "Screen time" page for the child's PCs. Same editor as Steam's, another module behind it.

type Status = { configured_children: string[]; signed_in: boolean; sign_in_valid: boolean | null; detail: string }

const FAMILY_SAFETY: PlaytimeService = { path: 'familysafety', name: 'Family Safety' }
// The module's own sign-in page, on the same machine as this Admin.
const LOGIN_URL = `${window.location.protocol}//${window.location.hostname}:8008/admin/login`
const FAMILY_URL = 'https://family.microsoft.com'

export function FamilySafetyManager({ children }: { children: ChildSummary[] }) {
  const t = useT()
  const [status, setStatus] = useState<Status | null>(null)
  const [state, setState] = useState<'loading' | 'off' | 'down' | 'ready'>('loading')

  useEffect(() => {
    call<Status>('/familysafety/status')
      .then(s => { setStatus(s); setState('ready') })
      .catch(e => setState(e instanceof HttpError && e.status === 404 ? 'off' : 'down'))
  }, [])

  if (state === 'off') return null  // module not set up: Admin's module panel says how
  const linked = children.filter(c => status?.configured_children.includes(c.id))
  const connected = state === 'ready' && status?.sign_in_valid === true
  const silent = state === 'ready' && status?.signed_in && status.sign_in_valid === null

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">💻 {t('familySafety.title')}</h2>
      <p className="text-xs text-white/50 mb-3">{t('familySafety.intro')}</p>

      <div className="bg-white/10 rounded-xl px-3 py-2 mb-3 text-xs text-white/80 flex flex-wrap gap-x-3 gap-y-1 items-center">
        {state === 'loading' && <span>{t('familySafety.loading')}</span>}
        {state === 'down' && <span className="text-amber-300">{t('familySafety.moduleDown')}</span>}
        {connected && <span className="text-green-300">✓ {t('familySafety.connected')}</span>}
        {silent && <span className="text-amber-300">⚠️ {t('familySafety.microsoftSilent')}</span>}
        {state === 'ready' && !connected && !silent && <span className="text-amber-300">⚠️ {t('familySafety.notConnected')}</span>}
        <a className="underline" href={LOGIN_URL} target="_blank" rel="noreferrer">
          {t(connected ? 'familySafety.signInAgain' : 'familySafety.signIn')}
        </a>
        <a className="underline" href={FAMILY_URL} target="_blank" rel="noreferrer">{t('familySafety.open')} ↗</a>
      </div>

      {connected && linked.map(c => <ChildPlaytime key={c.id} child={c} service={FAMILY_SAFETY} />)}
      {connected && linked.length === 0 && <p className="text-xs text-white/50">{t('familySafety.noChild')}</p>}
    </section>
  )
}
