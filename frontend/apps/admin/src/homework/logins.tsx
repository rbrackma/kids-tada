import { useState } from 'react'
import { Field, Note } from '../ui'
import { useT } from '../i18n'
import { SecretHelp } from '../SecretHelp'
import { ask } from '../dialog'

// Each child's login at the school (ADR-0071). It goes straight to the school module, which tries
// it, keeps it encrypted, and never gives it back: this page only learns whether it works.

export type SchoolLogin = {
  childId: string; state: 'ok' | 'broken' | 'disconnected'
  // Pronote: the school's address and whose account it is. Schulmanager: how it grades.
  url: string; typeUser: string; gradeScale: string
}

type Failure = 'refused' | 'unreachable' | 'storage' | 'address' | 'two_factor' | 'no_student' | 'wait' | 'failed'
type Choice = { field: 'institution_id' | 'student'; options: { id: string; label: string }[] }

// null: a module older than this page, which has no logins to give.
export async function fetchLogins(api: string): Promise<SchoolLogin[] | null> {
  const res = await fetch(`${api}/admin/logins`)
  if (res.status === 404) return null
  if (!res.ok) throw new Error(`logins ${res.status}`)
  return (await res.json()).map((l: Record<string, never>) => ({
    childId: l['child_id'], state: l['state'],
    url: l['url'] ?? '', typeUser: l['type_user'] ?? 'eleve', gradeScale: l['grade_scale'] ?? 'noten',
  }))
}

const EXAMPLE = 'https://…/pronote/eleve.html'
const typed = { autoComplete: 'off', autoCapitalize: 'none', autoCorrect: 'off', spellCheck: false } as const

export function SchoolLoginForm({ api, german, childId, login, defaultUrl, onChanged, onClose }: {
  api: string; german: boolean; childId: string; login?: SchoolLogin
  // The address a brother or sister already uses.
  defaultUrl: string
  onChanged: () => void; onClose: () => void
}) {
  const t = useT()
  const [url, setUrl] = useState(login?.url || defaultUrl)
  const [profile, setProfile] = useState(login?.typeUser ?? 'eleve')
  const [scale, setScale] = useState(login?.gradeScale ?? 'noten')
  const [user, setUser] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState<Failure | null>(null)
  // One login for several schools or children: what was picked so far, and what is asked now.
  const [picked, setPicked] = useState<Record<string, string>>({})
  const [choice, setChoice] = useState<Choice | null>(null)

  const address = `${api}/admin/logins/${encodeURIComponent(childId)}`
  const ready = user.trim() !== '' && password !== '' && (german || url.trim() !== '')

  const connect = async (choices = picked) => {
    if (!ready || busy) return
    setBusy(true); setFailure(null); setChoice(null); setPicked(choices)
    const body = german
      ? {
          email: user.trim(), password, grade_scale: scale, student: choices['student'] ?? '',
          institution_id: choices['institution_id'] ? Number(choices['institution_id']) : null,
        }
      : { url: url.trim(), username: user.trim(), password, type_user: profile }
    try {
      const res = await fetch(address, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      })
      if (res.ok) { setPassword(''); onChanged(); onClose(); return }
      const detail = (await res.json().catch(() => null))?.detail
      if (detail?.code === 'choose_school') setChoice({ field: 'institution_id', options: detail.options })
      else if (detail?.code === 'choose_student') setChoice({ field: 'student', options: detail.options })
      else if (['refused', 'unreachable', 'storage', 'two_factor', 'no_student', 'wait'].includes(detail?.code)) setFailure(detail.code)
      else setFailure(res.status === 422 ? 'address' : 'failed')
    } catch {
      setFailure('failed')
    } finally {
      setBusy(false)
    }
  }

  const disconnect = async () => {
    if (!await ask(t('homework.login.confirmDisconnect'), { yes: t('homework.login.disconnect'), danger: true })) return
    fetch(address, { method: 'DELETE' })
      .then(res => { if (!res.ok) throw new Error(`login ${res.status}`); onChanged(); onClose() })
      .catch(() => setFailure('failed'))
  }

  // Another login has other schools and other children.
  const retype = (set: (value: string) => void) => (value: string) => { set(value); setPicked({}); setChoice(null); setFailure(null) }

  return (
    <form
      className="mt-3 flex flex-col gap-3 rounded-xl border border-gray-200 bg-gray-50 p-3" autoComplete="off"
      onSubmit={e => { e.preventDefault(); connect() }}
    >
      {!german && (
        <>
          <Field label={t('homework.login.url')}>
            <input type="url" inputMode="url" className="field" {...typed} placeholder={EXAMPLE} maxLength={500} value={url} onChange={e => retype(setUrl)(e.target.value)} />
          </Field>
          <Field label={t('homework.login.profile')}>
            <select className="field" value={profile} onChange={e => setProfile(e.target.value)}>
              <option value="eleve">{t('homework.login.pupil')}</option>
              <option value="responsable">{t('homework.login.parent')}</option>
            </select>
          </Field>
        </>
      )}
      <Field label={t(german ? 'homework.login.email' : 'homework.login.username')}>
        <input type="text" className="field" {...typed} maxLength={200} value={user} onChange={e => retype(setUser)(e.target.value)} />
      </Field>
      <Field label={t('homework.login.password')}>
        <input type="password" className="field" {...typed} autoComplete="new-password" maxLength={500} value={password} onChange={e => retype(setPassword)(e.target.value)} />
      </Field>
      {german && (
        <Field label={t('homework.login.scale')}>
          <select className="field" value={scale} onChange={e => setScale(e.target.value)}>
            <option value="noten">{t('homework.login.noten')}</option>
            <option value="punkte">{t('homework.login.punkte')}</option>
          </select>
        </Field>
      )}
      {choice ? (
        <div className="flex flex-col gap-2">
          <p className="text-sm font-semibold">{t(choice.field === 'student' ? 'homework.login.whichChild' : 'homework.login.whichSchool')}</p>
          {choice.options.map(o => (
            <button key={o.id} type="button" className="btn btn-main" onClick={() => connect({ ...picked, [choice.field]: o.id })}>{o.label}</button>
          ))}
        </div>
      ) : (
        <button type="submit" disabled={!ready || busy} className="btn btn-main">
          {busy ? `⏳ ${t('homework.login.checking')}` : `🔌 ${t('homework.login.connect')}`}
        </button>
      )}
      {failure && <Note>{failure === 'failed' ? t('common.failed') : t(`homework.login.${failure}`)}</Note>}
      <p className="text-sm text-gray-700">🔒 {t('homework.login.secret')}</p>
      <SecretHelp what={german ? 'schulmanager' : 'pronote'} />
      {login && login.state !== 'disconnected' && (
        <button type="button" onClick={disconnect} className="btn btn-softbad">{t('homework.login.disconnect')}</button>
      )}
    </form>
  )
}
