import { useState } from 'react'
import { createPortal } from 'react-dom'
import { installDevice, openedAsApp, type InstallDevice } from '@kids-tada/ui'
import { useT } from './i18n'
import { OWN_SCREEN } from './ownScreen'

// The kiosk as an app, with its own icon and without the browser's bars (ADR-0083). A tablet or a
// phone that still shows it in a browser says so once; the steps stay in ❓ Help.

const HINT_KEY = 'install_hint_seen'
const DEVICES: InstallDevice[] = ['ios', 'android']
const STEPS = ['open', 'menu', 'add', 'done'] as const
// The public demo has nothing to install.
const DEMO = import.meta.env.MODE === 'demo'

function InstallSteps() {
  const t = useT()
  const [device, setDevice] = useState<InstallDevice>(() => installDevice() ?? 'ios')
  return (
    <div className="flex flex-col gap-4 text-gray-800">
      <div className="flex gap-2">
        {DEVICES.map(d => (
          <button
            key={d} onClick={() => setDevice(d)} aria-pressed={device === d}
            className={`flex-1 min-h-[3rem] px-3 rounded-xl font-bold border-2 ${device === d ? 'bg-blue-600 border-blue-600 text-white' : 'bg-white border-gray-300 text-gray-700'}`}
          >
            {t(`install.device.${d}`)}
          </button>
        ))}
      </div>
      <ol className="flex flex-col gap-3">
        {STEPS.map((step, i) => (
          <li key={step} className="flex gap-3">
            <span aria-hidden="true" className="shrink-0 w-9 h-9 rounded-full bg-blue-100 text-blue-800 font-extrabold flex items-center justify-center">{i + 1}</span>
            <span className="flex-1 min-w-0">
              <span className="block text-lg font-bold">{t(`install.${device}.${step}`)}</span>
              <span className="block text-base text-gray-600 break-words">{t(`install.${device}.${step}Text`, { address: window.location.origin + (OWN_SCREEN === null ? '' : window.location.pathname) })}</span>
            </span>
          </li>
        ))}
      </ol>
      <p className="text-sm text-gray-600">{t('install.note')}{device === 'android' && ` ${t('install.androidNote')}`}</p>
    </div>
  )
}

/** In ❓ Help → « Getting started »: folded, for the day somebody looks for it. */
export function InstallCard() {
  const t = useT()
  const [open, setOpen] = useState(false)
  if (DEMO) return null
  return (
    <div className="rounded-3xl bg-white border-2 border-gray-200 overflow-hidden">
      <button onClick={() => setOpen(o => !o)} aria-expanded={open} className="w-full flex items-center gap-3 px-5 py-4 text-left active:bg-gray-100">
        <img src={`${import.meta.env.BASE_URL}icon-192.png`} alt="" className="w-12 h-12 rounded-xl" />
        <span className="flex-1 min-w-0">
          <span className="block text-xl font-extrabold">{t('install.title')}</span>
          <span className="block text-base text-gray-600">{t('install.why')}</span>
        </span>
        <span aria-hidden="true" className="text-2xl text-gray-400">{open ? '▾' : '▸'}</span>
      </button>
      {open && <div className="px-5 pb-5"><InstallSteps /></div>}
    </div>
  )
}

/** Once, under the top bar, on a tablet or a phone where it isn't installed yet. */
export function InstallHint() {
  const t = useT()
  const [seen, setSeen] = useState(() => DEMO || localStorage.getItem(HINT_KEY) === 'true' || installDevice() === null || openedAsApp())
  const [open, setOpen] = useState(false)
  const dismiss = () => {
    localStorage.setItem(HINT_KEY, 'true')
    setSeen(true); setOpen(false)
  }
  if (seen) return null
  return (
    <>
      <div className="flex items-center gap-3 px-4 py-2 bg-blue-600 text-white">
        <img src={`${import.meta.env.BASE_URL}icon-192.png`} alt="" className="w-10 h-10 rounded-lg" />
        <span className="flex-1 min-w-0 text-base font-bold">{t('install.hint')}</span>
        <button onClick={() => setOpen(true)} className="shrink-0 min-h-[2.75rem] px-4 rounded-full bg-white text-blue-700 font-bold active:scale-95">{t('install.how')}</button>
        <button onClick={dismiss} className="shrink-0 min-h-[2.75rem] px-4 rounded-full bg-white/20 active:scale-95">{t('install.later')}</button>
      </div>
      {open && createPortal(
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" onClick={() => setOpen(false)}>
          <div role="dialog" aria-modal="true" aria-label={t('install.title')} className="bg-white rounded-3xl shadow-2xl w-full max-w-xl max-h-[94vh] overflow-y-auto p-6 flex flex-col gap-4" onClick={e => e.stopPropagation()}>
            <div className="flex justify-between items-center text-gray-800">
              <h2 className="text-2xl font-bold">📲 {t('install.title')}</h2>
              <button onClick={() => setOpen(false)} className="text-2xl leading-none px-2 text-gray-400 hover:text-gray-700" aria-label={t('help.close')}>✕</button>
            </div>
            <InstallSteps />
            <button onClick={dismiss} className="min-h-[3rem] rounded-xl bg-blue-600 text-white font-bold active:scale-95">{t('install.understood')}</button>
          </div>
        </div>,
        document.body,
      )}
    </>
  )
}
