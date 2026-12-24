import { ReactNode, useState } from 'react'
import { LinkQrCode } from './HomeworkLinks'
import { useT } from './i18n'

// The one look for « this connection needs a parent » on the kiosk: status, numbered steps,
// then a QR code in the middle. Every section of the ⚙️ dialog uses `ConnectionCard`; the
// Google Tasks pop-up and the database's by-hand guide use the same `Steps` and `GuideQr`.
// A new connection gets a card here, never its own layout, and always a guide QR code.

export const QR_SIZE = 200

const DOCS = 'https://github.com/rbrackma/kids-tada/blob/main/docs/'
// Links carrying no secret. No link into Admin or a module here: this is a child's screen
// (ADR-0049).
export const guideUrl = (path: string) => DOCS + path

export function Steps({ steps }: { steps: ReactNode[] }) {
  return (
    <ol className="flex flex-col gap-2.5">
      {steps.map((step, i) => (
        <li key={i} className="flex gap-3 text-sm">
          <span className="shrink-0 w-6 h-6 rounded-full bg-sky-600 text-white text-xs font-bold flex items-center justify-center" aria-hidden="true">{i + 1}</span>
          <div className="flex-1 min-w-0 pt-0.5">{step}</div>
        </li>
      ))}
    </ol>
  )
}

// The middle of every card: a QR code (or what stands in for it), and what it does.
export function QrSlot({ children, caption }: { children: ReactNode; caption?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 pt-1 text-center">
      {children}
      {caption && <p className="text-sm text-gray-600 max-w-sm">{caption}</p>}
    </div>
  )
}

export function GuideQr({ url, caption }: { url: string; caption?: string }) {
  const t = useT()
  return (
    <QrSlot caption={<>📖 {caption ?? t('connections.guideQr')}</>}>
      <LinkQrCode url={url} size={QR_SIZE} />
    </QrSlot>
  )
}

export function ConnectionCard({ icon, name, status, manages, alert, intro, steps, note, howTo, children }: {
  icon: string
  name: string
  status: string
  manages?: string | null // whose: the children behind this connection
  alert: boolean // needs a parent: highlighted, with its steps already open
  intro: string // where and how long
  steps: ReactNode[]
  note?: string
  howTo?: string // for a connection never made: « Comment faire ? » rather than « … se reconnecter ? »
  children: ReactNode // the QR code: `GuideQr`, or `QrSlot`
}) {
  const t = useT()
  // null: follow `alert`. A tap decides from then on.
  const [chosen, setChosen] = useState<boolean | null>(null)
  const open = chosen ?? alert
  return (
    <section className={`rounded-2xl px-4 py-4 flex flex-col gap-3 border ${alert ? 'border-amber-400 bg-amber-50' : 'border-gray-200'}`}>
      <h3 className="font-bold text-lg">{icon} {name}</h3>
      <p className="text-sm">{status}</p>
      {manages && <p className="text-sm font-semibold">👧 {manages}</p>}
      <button
        onClick={() => setChosen(!open)} aria-expanded={open}
        className="self-start min-h-[2.75rem] px-4 rounded-xl bg-gray-100 text-gray-800 text-sm font-semibold hover:bg-gray-200 active:scale-95"
      >
        {open ? '▾' : '▸'} {howTo ?? t('connections.howTo')}
      </button>
      {open && (
        <>
          <p className="text-sm font-semibold">{intro}</p>
          <Steps steps={steps} />
          {children}
          {note && <p className="text-xs text-gray-500 text-center">{note}</p>}
        </>
      )}
    </section>
  )
}
