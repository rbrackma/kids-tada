import { useState } from 'react'
import { installDevice, openedAsApp, type InstallDevice } from '@kids-tada/ui'
import { Section } from '../ui'
import { useT } from '../i18n'

// Admin as an app on a parent's phone (ADR-0083): offered once on « Aujourd'hui », then always
// from the links on the left (☰ on a phone), on a page of its own.

const HINT_KEY = 'admin.installHint'
const HERE = '#system/install'
const DEVICES: InstallDevice[] = ['ios', 'android']
const STEPS = ['open', 'menu', 'add', 'done'] as const

export function InstallSection() {
  const t = useT()
  const [device, setDevice] = useState<InstallDevice>(() => installDevice() ?? 'ios')
  return (
    <Section icon="📲" title={t('install.title')}>
      <div className="card text-sm flex flex-col gap-3">
        <p className="flex items-center gap-3">
          <img src="/icon-192.png" alt="" className="w-12 h-12 rounded-xl" />
          <span className="flex-1 min-w-0">{t('install.why')}</span>
        </p>
        <div className="flex gap-2">
          {DEVICES.map(d => (
            <button key={d} type="button" onClick={() => setDevice(d)} aria-pressed={device === d} className={`btn flex-1 ${device === d ? 'btn-main' : 'btn-soft'}`}>
              {t(`install.device.${d}`)}
            </button>
          ))}
        </div>
        <ol className="flex flex-col gap-3">
          {STEPS.map((step, i) => (
            <li key={step} className="flex gap-3">
              <span aria-hidden="true" className="shrink-0 w-8 h-8 rounded-full bg-indigo-100 text-indigo-800 font-bold grid place-items-center">{i + 1}</span>
              <span className="flex-1 min-w-0">
                <span className="block font-bold">{t(`install.${device}.${step}`)}</span>
                <span className="block text-gray-700 break-words">{t(`install.${device}.${step}Text`, { address: window.location.origin })}</span>
              </span>
            </li>
          ))}
        </ol>
        <p className="text-xs text-gray-600">{t('install.note')}{device === 'android' && ` ${t('install.androidNote')}`}</p>
      </div>
    </Section>
  )
}

export function InstallHint() {
  const t = useT()
  const [seen, setSeen] = useState(() => localStorage.getItem(HINT_KEY) === '1' || installDevice() === null || openedAsApp())
  if (seen) return null
  const done = () => { localStorage.setItem(HINT_KEY, '1'); setSeen(true) }
  return (
    <div className="card mb-5 flex items-center gap-1 !pr-1">
      <a href={HERE} onClick={done} className="flex-1 min-w-0 flex items-center gap-3">
        <img src="/icon-192.png" alt="" className="w-12 h-12 rounded-xl" />
        <span className="flex-1 min-w-0">
          <span className="block text-base font-bold">{t('install.title')}</span>
          <span className="block text-sm text-gray-700">{t('install.hint')}</span>
        </span>
        <span aria-hidden="true" className="text-2xl text-gray-500">›</span>
      </a>
      <button type="button" onClick={done} aria-label={t('install.later')} className="w-11 h-11 grid place-items-center text-lg text-gray-500">✕</button>
    </div>
  )
}
