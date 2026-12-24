import { useCallback, useEffect, useState } from 'react'
import { useLanguage } from '@kids-tada/i18n'
import { ChildSummary } from '../shared'
import { STATUS_LINK, Section, StatusLine } from '../ui'
import { SecretHelp } from '../SecretHelp'
import { useT } from '../i18n'
import { call, HttpError } from '../request'
import { ChildPlaytime, PlaytimeService } from './steam'
import { ChildLinks } from './child_links'
import { ManagedBy, ManagedChip, type SystemControl } from './managed_by'

// Windows time, managed from Admin (ADR-0066): the limits of Microsoft Family Safety's
// "Screen time" page for the child's PCs. Same editor as Steam's, another module behind it.

type Status = { configured_children: string[]; signed_in: boolean; sign_in_valid: boolean | null; detail: string }

const FAMILY_SAFETY: PlaytimeService = { path: 'familysafety', name: 'Family Safety' }
// The module's own sign-in page, on the same machine as this Admin.
const LOGIN_URL = `${window.location.protocol}//${window.location.hostname}:8008/admin/login`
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

  if (state === 'off') return null  // module not set up: Admin's module panel says how
  const linked = children.filter(c => status?.configured_children.includes(c.id))
  const connected = state === 'ready' && status?.sign_in_valid === true
  const silent = state === 'ready' && status?.signed_in && status.sign_in_valid === null

  return (
    <Section fold="family-safety" icon="💻" title={<>{t('familySafety.title')}<ManagedChip control={control} /></>} help={t('familySafety.intro')}>
      {/* First: until a child has an account here, nothing below is about them. */}
      {connected && <ChildLinks provider="family_safety" children={children} onChanged={load} />}
      <ManagedBy control={control} />
      <StatusLine>
        {state === 'loading' && <span>{t('familySafety.loading')}</span>}
        {state === 'down' && <span className="text-amber-300">{t('familySafety.moduleDown')}</span>}
        {connected && <span className="text-green-300">✓ {t('familySafety.connected')}</span>}
        {silent && <span className="text-amber-300">⚠️ {t('familySafety.microsoftSilent')}</span>}
        {state === 'ready' && !connected && !silent && <span className="text-amber-300">⚠️ {t('familySafety.notConnected')}</span>}
        <a className={STATUS_LINK} href={`${LOGIN_URL}?lang=${language}`} target="_blank" rel="noreferrer">
          {t(connected ? 'familySafety.signInAgain' : 'familySafety.signIn')}
        </a>
        <a className={STATUS_LINK} href={FAMILY_URL} target="_blank" rel="noreferrer">{t('familySafety.open')} ↗</a>
      </StatusLine>
      <div className="mb-3"><SecretHelp what="familysafety" /></div>

      {control.managed !== false && connected && linked.map(c => <ChildPlaytime key={c.id} child={c} service={FAMILY_SAFETY} />)}
    </Section>
  )
}
