import { useCallback, useEffect, useState } from 'react'
import { useLanguage } from '@kids-tada/i18n'
import { ChildSummary, moduleApi } from '../shared'
import { STATUS_LINK } from '../ui'
import { WindowsApps } from './family_safety_apps'
import { NotSetUp } from './screens'
import { SystemPage } from './system_page'
import { useT } from '../i18n'
import { call, HttpError } from '../request'
import { ChildPlaytime, PlaytimeService } from './steam'
import type { SystemControl } from './managed_by'

// Family Safety, managed from Admin (ADR-0066): the limits of its "Screen time" page for the
// child's PCs. Same editor as Steam's, another module behind it.

type Status = { configured_children: string[]; signed_in: boolean; sign_in_valid: boolean | null; detail: string }

const FAMILY_SAFETY: PlaytimeService = { path: 'familysafety', name: 'Family Safety' }
// The module's own sign-in page, on the same machine as this Admin.
const LOGIN_URL = `${moduleApi('familysafety')}/admin/login`
const FAMILY_URL = 'https://family.microsoft.com'

export function FamilySafetyManager({ children, control }: { children: ChildSummary[]; control: SystemControl }) {
  const t = useT()
  const language = useLanguage()
  const [status, setStatus] = useState<Status | null>(null)
  const [state, setState] = useState<'loading' | 'off' | 'down' | 'ready'>('loading')

  const load = useCallback(() => {
    call<Status>('/familysafety/status')
      .then(s => { setStatus(s); setState('ready') })
      .catch(e => setState(e instanceof HttpError && e.status === 404 ? 'off' : 'down'))
  }, [])
  useEffect(load, [load])

  if (state === 'off') return <NotSetUp name="Family Safety" />
  const connected = state === 'ready' && status?.sign_in_valid === true
  const silent = state === 'ready' && status?.signed_in && status.sign_in_valid === null

  return (
    <SystemPage
      provider="family_safety" icon="💻" help={t('familySafety.intro')} control={control} children={children}
      linkedIds={status?.configured_children ?? []} state={state} connected={connected} secret="familysafety"
      problem={t(state === 'down' ? 'familySafety.moduleDown' : silent ? 'familySafety.microsoftSilent' : 'familySafety.notConnected')}
      reload={load} render={c => (connected ? <><ChildPlaytime child={c} service={FAMILY_SAFETY} /><WindowsApps child={c} /></> : null)}
      signIn={<>
        <a className={STATUS_LINK} href={`${LOGIN_URL}?lang=${language}`} target="_blank" rel="noreferrer">{t(connected ? 'familySafety.signInAgain' : 'familySafety.signIn')}</a>
        <a className={STATUS_LINK} href={FAMILY_URL} target="_blank" rel="noreferrer">{t('familySafety.open')} ↗</a>
      </>}
    />
  )
}
