import { useEffect, useRef, useState } from 'react'
import { useT } from './i18n'

// Kids-TaDa's own pop-up, instead of the browser's confirm() and alert(), which show the NAS's
// address, look like a warning from elsewhere, and can be blocked. `frontend/scripts/check-texts.mjs`
// refuses those two; the rules are in .claude/skills/homemade-popups.
//
//   if (!await ask(t('rewards.confirmDelete'), { yes: t('common.delete'), danger: true })) return
//   tell(t('common.failed'))

type Options = { yes: string; danger?: boolean }
type Open = { text: string; options: Options | null; answer: (yes: boolean) => void }

let show: ((dialog: Open) => void) | null = null

// `yes` is what the button does (« Tout supprimer »), never « OK ». Everything else means no.
export function ask(text: string, options: Options): Promise<boolean> {
  return new Promise(answer => { if (show) show({ text, options, answer }); else answer(false) })
}

// Something to know, with one button. Beside a form, a <Note> is better: it stays there.
export function tell(text: string): Promise<boolean> {
  return new Promise(answer => { if (show) show({ text, options: null, answer }); else answer(false) })
}

// Once, in App.
export function DialogHost() {
  const t = useT()
  const [open, setOpen] = useState<Open | null>(null)
  const current = useRef<Open | null>(null)
  const box = useRef<HTMLDialogElement>(null)

  const close = (yes: boolean) => {
    const was = current.current
    current.current = null
    setOpen(null)
    was?.answer(yes)
  }

  useEffect(() => {
    show = next => {
      current.current?.answer(false) // one at a time
      current.current = next
      setOpen(next)
    }
    // « Back » on a phone leaves the page the question was about.
    const left = () => close(false)
    window.addEventListener('popstate', left)
    return () => { show = null; window.removeEventListener('popstate', left) }
  }, [])

  useEffect(() => {
    if (open && !box.current?.open) box.current?.showModal()
  }, [open])

  if (!open) return null
  // The question is the title; what follows it is the explanation.
  const [, question = open.text, rest = ''] = open.text.match(/^([^?]+\?)\s+([\s\S]+)$/) ?? []
  const { options } = open
  return (
    <dialog
      ref={box} aria-labelledby="dialog-title" aria-describedby={rest ? 'dialog-text' : undefined}
      onCancel={e => { e.preventDefault(); close(false) }} // Escape
      onClick={e => { if (e.target === e.currentTarget) close(false) }} // beside the card
      className="m-auto w-[calc(100%-2rem)] max-w-md max-h-[85vh] overflow-y-auto rounded-3xl bg-white p-0 text-gray-900 shadow-2xl backdrop:bg-black/70"
    >
      <div className="flex flex-col gap-3 p-6">
        <p aria-hidden="true" className="text-4xl">{!options ? '💬' : options.danger ? '🗑️' : '🤔'}</p>
        <h2 id="dialog-title" className="text-xl font-bold">{question}</h2>
        {rest && <p id="dialog-text" className="text-base text-gray-700 whitespace-pre-line">{rest}</p>}
        <div className="mt-2 flex flex-col-reverse gap-2 sm:flex-row">
          {/* The one that changes nothing has the focus: Enter by mistake deletes nothing. */}
          <button type="button" autoFocus onClick={() => close(false)} className={`btn min-h-[3rem] flex-1 text-base ${options ? 'btn-soft' : 'btn-main'}`}>
            {t(options ? 'common.cancel' : 'common.understood')}
          </button>
          {options && (
            <button type="button" onClick={() => close(true)} className={`btn min-h-[3rem] flex-1 text-base ${options.danger ? 'btn-bad' : 'btn-main'}`}>{options.yes}</button>
          )}
        </div>
      </div>
    </dialog>
  )
}
