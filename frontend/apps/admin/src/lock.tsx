import { type ReactNode, useCallback, useEffect, useState } from 'react'
import { API } from './shared'
import { Chevron, Field, Note, Section, Switch } from './ui'
import { useT } from './i18n'
import { HttpError, call, errorText } from './request'

// The optional 6-digit code of Admin (ADR-0049). The backend enforces it: here is only the page that
// asks for it, and the setting. The device is remembered by a cookie this page can't read.

type Lock = { enabled: boolean; unlocked: boolean; wait_seconds: number }

const NEEDED = 'admin-code-needed'
const NAS_COMMAND = 'sudo docker exec kids-tada-backend python -m app.admin_code_off'
const LENGTH = 6

// The backend is on another port, so the browser leaves the cookie out unless each request says so.
// Said here once for every fetch of Admin, the ones still to be written included. Only once the backend
// has answered to it: an older one refuses such requests altogether.
let withCookie = false
export function installCookie() {
  const plain = window.fetch.bind(window)
  window.fetch = async (input, init) => {
    const address = input instanceof Request ? input.url : String(input)
    if (!address.startsWith(`${API}/`)) return plain(input, init)
    const res = await plain(input, withCookie ? { credentials: 'include', ...init } : init)
    if (res.status === 401 && res.headers.get('X-Error-Code') === 'code_needed') window.dispatchEvent(new Event(NEEDED))
    return res
  }
}

async function readLock(): Promise<Lock> {
  const res = await fetch(`${API}/admin/lock`, { credentials: 'include', cache: 'no-store' })
  if (!res.ok) throw new Error(String(res.status))
  const lock: Lock = await res.json()
  withCookie = true
  return lock
}

const post = (path: string, code: string) => call(`/admin/lock${path}`, 'POST', { code })

/** Shows Admin, or the page that asks for the code. */
export function LockGate({ children }: { children: ReactNode }) {
  // Null: not known yet. A backend that is off or older has no code to ask for: Admin says the rest.
  const [lock, setLock] = useState<Lock | null>(null)
  const [round, setRound] = useState(0)

  const check = useCallback(async () => {
    const before = withCookie
    try {
      const now = await readLock()
      setLock(now)
      // The backend was off when Admin opened: what was asked without the cookie is asked again.
      if (!before && now.unlocked) setRound(n => n + 1)
    } catch {
      setLock(l => l ?? { enabled: false, unlocked: true, wait_seconds: 0 })
    }
  }, [])
  useEffect(() => {
    check()
    window.addEventListener(NEEDED, check)
    return () => window.removeEventListener(NEEDED, check)
  }, [check])

  if (lock === null) return <div className="min-h-screen bg-[#0d1424]" />
  if (lock.enabled && !lock.unlocked) return <LockPage lock={lock} onOpened={readLock} onLock={setLock} />
  return <div key={round}>{children}</div>
}

function CodeInput({ value, onChange, label, isNew = false, autoFocus = false }: {
  value: string; onChange: (code: string) => void; label: string; isNew?: boolean; autoFocus?: boolean
}) {
  return (
    <Field label={label}>
      <input
        className="field text-center !text-2xl tracking-[0.4em]" type="password" inputMode="numeric" maxLength={LENGTH} autoFocus={autoFocus}
        autoComplete={isNew ? 'new-password' : 'current-password'} value={value} onChange={e => onChange(e.target.value.replace(/\D/g, ''))}
      />
    </Field>
  )
}

function LockPage({ lock, onOpened, onLock }: { lock: Lock; onOpened: () => Promise<Lock>; onLock: (lock: Lock) => void }) {
  const t = useT()
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState<string | null>(null)
  const [help, setHelp] = useState(false)

  const open = async (given: string) => {
    setBusy(true); setFailed(null)
    try {
      await post('/open', given)
      const now = await onOpened()
      // The code was right, yet the backend doesn't know this device: the cookie wasn't kept.
      if (!now.unlocked) setFailed(t('lock.noCookie'))
      onLock(now)
    } catch (e) {
      setFailed(errorText(e, t))
      setCode('')
    } finally {
      setBusy(false)
    }
  }
  const change = (value: string) => {
    setCode(value)
    if (value.length === LENGTH && !busy) open(value)
  }

  return (
    <main className="min-h-screen bg-[#0d1424] text-white px-4 py-10 flex flex-col items-center">
      <div className="w-full max-w-sm flex flex-col gap-4">
        <h1 className="text-center text-2xl font-extrabold"><span aria-hidden="true" className="block text-6xl mb-3">🔒</span>{t('lock.title')}</h1>
        <form className="card flex flex-col gap-3" onSubmit={e => { e.preventDefault(); if (code.length === LENGTH && !busy) open(code) }}>
          <CodeInput label={t('lock.code')} value={code} onChange={change} autoFocus />
          {failed ? <Note>{failed}</Note> : lock.wait_seconds > 0 && <Note>{t('failure.code.code_wait')}</Note>}
          <button className="btn btn-main" disabled={busy || code.length < LENGTH}>{t('lock.open')}</button>
          <p className="text-sm text-gray-700">{t('lock.once')}</p>
        </form>
        <div className="rounded-2xl bg-white/10">
          <button type="button" onClick={() => setHelp(o => !o)} aria-expanded={help} className="w-full min-h-[3rem] px-3 flex items-center gap-2 text-left font-semibold">
            <Chevron open={help} />{t('lock.forgot')}
          </button>
          {help && (
            <div className="px-4 pb-4 text-sm flex flex-col gap-2">
              <p>{t('lock.forgotWhy')}</p>
              <ol className="list-decimal pl-5 flex flex-col gap-2">
                <li>{t('lock.forgot1')}</li>
                <li>
                  {t('lock.forgot2')}
                  <pre className="mt-1 rounded-lg bg-black/40 px-3 py-2 text-xs font-mono whitespace-pre-wrap break-words select-all">{NAS_COMMAND}</pre>
                </li>
                <li>{t('lock.forgot3')}</li>
              </ol>
              <button type="button" className="btn btn-soft" onClick={() => { onOpened().then(onLock).catch(() => setFailed(t('failure.silent'))) }}>{t('lock.again')}</button>
            </div>
          )}
        </div>
      </div>
    </main>
  )
}

/** Système → Réglages: the code, on or off. */
export function LockSection() {
  const t = useT()
  const [on, setOn] = useState<boolean | null>(null)
  const [form, setForm] = useState<'new' | 'change' | 'off' | null>(null)
  const [current, setCurrent] = useState('')
  const [code, setCode] = useState('')
  const [again, setAgain] = useState('')
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null)
  useEffect(() => { readLock().then(l => setOn(l.enabled)).catch(() => {}) }, [])
  // Not known, or a backend that can't do it yet.
  if (on === null) return null

  const show = (next: typeof form) => {
    setForm(f => (f === next ? null : next)); setCurrent(''); setCode(''); setAgain(''); setNote(null)
  }
  const different = again.length === LENGTH && again !== code
  const ready = (form === 'new' || current.length === LENGTH) && (form === 'off' || (code.length === LENGTH && again === code))
  const save = async () => {
    setBusy(true); setNote(null)
    try {
      if (form === 'off') await post('/off', current)
      else await call('/admin/lock', 'PUT', form === 'change' ? { code, current } : { code })
      const now = await readLock()
      show(null)
      setOn(now.enabled)
      setNote({ ok: true, text: t(form === 'off' ? 'lock.savedOff' : 'lock.savedOn') })
      // Set, but this browser keeps no cookie: better known now than at the next visit.
      if (now.enabled && !now.unlocked) setNote({ ok: false, text: t('lock.noCookie') })
    } catch (e) {
      setNote({ ok: false, text: errorText(e, t) })
      if (e instanceof HttpError && e.code === 'code_wrong') setCurrent('')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Section icon="🔒" title={t('lock.title')} help={t('lock.help')}>
      <div className="card flex flex-col gap-3">
        <Switch on={on} disabled={busy} title={t('lock.switch')} text={t(on ? 'lock.on' : 'lock.off')} onClick={() => show(on ? 'off' : 'new')} />
        {on && form === null && <button type="button" className="btn btn-soft" onClick={() => show('change')}>{t('lock.change')}</button>}
        {form && (
          <form className="flex flex-col gap-3 border-t border-gray-200 pt-3" onSubmit={e => { e.preventDefault(); if (ready && !busy) save() }}>
            {form !== 'new' && <CodeInput label={t('lock.current')} value={current} onChange={setCurrent} autoFocus />}
            {form !== 'off' && (
              <>
                <CodeInput label={t('lock.newCode')} value={code} onChange={setCode} isNew autoFocus={form === 'new'} />
                <CodeInput label={t('lock.repeat')} value={again} onChange={setAgain} isNew />
                {different && <Note>{t('lock.different')}</Note>}
              </>
            )}
            <div className="flex gap-2">
              <button type="button" className="btn btn-soft flex-1" disabled={busy} onClick={() => show(null)}>{t('lock.cancel')}</button>
              <button className="btn btn-main flex-1" disabled={!ready || busy}>{t(form === 'off' ? 'lock.switchOff' : 'common.save')}</button>
            </div>
          </form>
        )}
        {note && <Note ok={note.ok}>{note.text}</Note>}
      </div>
    </Section>
  )
}
