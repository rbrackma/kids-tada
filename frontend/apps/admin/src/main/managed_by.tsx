import { useState } from 'react'
import { Note, Switch } from '../ui'
import { useT } from '../i18n'
import type { ScreenTimeRewards } from './screen_time'

// Who decides a system's limits (ADR-0070): Kids-TaDa, or only the system's own app. One switch on
// the page of Steam, Family Safety and Family Link, with what its position means written under it.
// The backend enforces it; here the limits are simply not offered any more.

export type SystemControl = {
  // Null: not known (still loading, or a backend that can't do it yet): no switch is shown.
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

// Under the section's title, so it shows while the section is closed. Nothing to say while all is as usual.
export function ManagedChip({ control }: { control: SystemControl }) {
  const t = useT()
  if (control.managed !== false) return null
  return <span className="chip block w-fit my-1 bg-amber-200 text-amber-950">⏸ {t('managedBy.notKidsTada')}</span>
}

export function ManagedBy({ control }: { control: SystemControl }) {
  const t = useT()
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  const { managed, name } = control
  if (managed === null) return null

  const toggle = () => {
    setBusy(true); setFailed(false)
    control.change(!managed).catch(() => setFailed(true)).finally(() => setBusy(false))
  }
  return (
    <div className="card mb-3 !py-2">
      <Switch
        on={managed} disabled={busy} onClick={toggle} title={t('managedBy.title')}
        text={t(managed ? 'managedBy.on' : 'managedBy.off', { name })}
      />
      {failed && <Note>{t('managedBy.failed')}</Note>}
    </div>
  )
}
