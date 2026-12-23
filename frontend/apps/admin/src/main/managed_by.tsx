import { useState } from 'react'
import { Note } from '../ui'
import { useT } from '../i18n'
import type { ScreenTimeRewards } from './screen_time'

// Who decides a system's limits (ADR-0070): Kids-TaDa, or only the system's own app. One question at
// the top of Steam, Family Safety and Family Link, with what each answer changes written under it.
// The backend enforces the answer; here the limits are simply not offered any more.

export type SystemControl = {
  // Null: not known (still loading, or a backend that can't do it yet): no question is asked.
  managed: boolean | null
  name: string
  change: (managed: boolean) => Promise<void>
}

export function systemControl(rewards: ScreenTimeRewards, id: string, name: string): SystemControl {
  return {
    name, managed: rewards.providers.find(p => p.id === id)?.managed ?? null,
    change: managed => rewards.setManaged(id, managed),
  }
}

// Under the section's title, so the answer shows while the section is closed.
export function ManagedChip({ control }: { control: SystemControl }) {
  const t = useT()
  if (control.managed === null) return null
  return control.managed
    ? <span className="chip block w-fit my-1 bg-green-100 text-green-900">✓ {t('managedBy.kidsTada')}</span>
    : <span className="chip block w-fit my-1 bg-amber-200 text-amber-950">⏸ {t('managedBy.notKidsTada')}</span>
}

export function ManagedBy({ control }: { control: SystemControl }) {
  const t = useT()
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  const { managed, name } = control
  if (managed === null) return null

  const choose = (value: boolean) => {
    if (busy || value === managed) return
    setBusy(true); setFailed(false)
    control.change(value).catch(() => setFailed(true)).finally(() => setBusy(false))
  }
  const option = (value: boolean, title: string, text: string) => (
    <button
      type="button" role="radio" aria-checked={managed === value} disabled={busy} onClick={() => choose(value)}
      className={`w-full rounded-xl border-2 px-3 py-2.5 flex items-start gap-3 text-left ${
        managed === value ? 'border-indigo-600 bg-indigo-50' : 'border-gray-300 bg-white'
      }`}
    >
      <span aria-hidden="true" className={`mt-0.5 w-5 h-5 shrink-0 rounded-full border-2 grid place-items-center ${managed === value ? 'border-indigo-600' : 'border-gray-400'}`}>
        {managed === value && <span className="w-2.5 h-2.5 rounded-full bg-indigo-600" />}
      </span>
      <span className="flex-1 min-w-0">
        <span className="block font-bold">{title}</span>
        <span className="block text-xs text-gray-700">{text}</span>
      </span>
    </button>
  )

  return (
    <div className="card mb-3 flex flex-col gap-2 text-sm">
      <p className="text-base font-bold">{t('managedBy.question')}</p>
      <div role="radiogroup" aria-label={t('managedBy.question')} className="flex flex-col gap-2">
        {option(true, t('managedBy.kidsTada'), t('managedBy.kidsTadaText', { name }))}
        {option(false, t('managedBy.only', { name }), t('managedBy.onlyText', { name }))}
      </div>
      {!managed && <p className="text-xs text-gray-700">{t('managedBy.after')}</p>}
      {failed && <Note>{t('managedBy.failed')}</Note>}
    </div>
  )
}
