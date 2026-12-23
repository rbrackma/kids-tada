import { useT } from './i18n'
import { Chevron, Rich } from './ui'
import { useState } from 'react'

// Under every place where a password, key, token or file is given (ADR-0080): what the right one
// looks like, and where to read back the one that was given. Never here: Admin only ever learns
// whether a secret works. That rule is in the skill `sensitive-data` and must stay.

const GUIDES = 'https://github.com/rbrackma/kids-tada/blob/main/docs/'

// What it looks like, made up. Steam and Microsoft: nothing is typed here, so there is no example.
const KINDS = {
  giphy: { example: 'aB3dE5fG7hJ9kL1mN3pQ5rS7tU9vW1xY', guide: 'how-to/connect-giphy.md' },
  google: {
    example: '{\n  "token": "ya29.…",\n  "refresh_token": "1//0…",\n  "client_id": "….apps.googleusercontent.com",\n  "client_secret": "GOCSPX-…",\n  …\n}',
    guide: 'how-to/get-started.md#step-2--google-tasks-optional',
  },
  pronote: { example: 'https://0123456a.index-education.net/pronote/eleve.html', guide: 'how-to/enable-homework.md' },
  schulmanager: { example: 'login.schulmanager-online.de', guide: 'how-to/enable-schulmanager.md' },
  familylink: { example: 'SAPISID=…; __Secure-1PSID=…; __Secure-1PSIDTS=…', guide: 'how-to/enable-familylink.md#renew-the-cookie-when-it-expires' },
  steam: { example: null, guide: 'how-to/enable-steam.md' },
  familysafety: { example: null, guide: 'how-to/enable-familysafety.md' },
} as const

export function SecretHelp({ what }: { what: keyof typeof KINDS }) {
  const t = useT()
  const [open, setOpen] = useState(false)
  const { example, guide } = KINDS[what]
  const command = `sudo sh scripts/show-secrets.sh ${what}`
  return (
    <div className="rounded-xl border border-gray-200 bg-white text-gray-900 text-sm">
      <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open} className="w-full min-h-[2.75rem] px-3 flex items-center gap-2 text-left font-semibold">
        <Chevron open={open} dark />
        🛠 {t('secretHelp.title')}
      </button>
      {open && (
        <div className="px-3 pb-3 flex flex-col gap-3">
          <div>
            <p>{t(`secretHelp.${what}`)}</p>
            {example && (
              <>
                <p className="mt-2 font-semibold">{t('secretHelp.looksLike')}</p>
                <pre className="mt-1 rounded-lg bg-gray-100 px-3 py-2 text-xs font-mono whitespace-pre-wrap break-all">{example}</pre>
              </>
            )}
            <a href={GUIDES + guide} target="_blank" rel="noreferrer" className="inline-flex items-center min-h-[2.75rem] font-semibold text-blue-700 underline">📖 {t('modulePanel.guide')} ↗</a>
          </div>
          <div className="border-t border-gray-200 pt-3">
            <p className="font-semibold">{t('secretHelp.nasTitle')}</p>
            <p><Rich text={t('secretHelp.nas')} nodes={{ folder: <code className="font-mono">kids-tada</code> }} /></p>
            <pre className="mt-1 rounded-lg bg-gray-100 px-3 py-2 text-xs font-mono whitespace-pre-wrap break-all">{command}</pre>
            <p className="mt-2">🔒 {t('secretHelp.why')}</p>
          </div>
        </div>
      )}
    </div>
  )
}
