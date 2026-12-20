import { useT } from '../i18n'
import { WithFlags } from '../ui'
import { ModuleInfo } from './ModulesPanel'

// The top of every main tab (ADR-0065): its icon and name in the tab's colour, what it is, which
// containers make it up and whether they are on. A new user opening "Scans" for the first time
// learns here that it needs two containers, and that neither is running yet, without reading a
// guide first. The states are plain text with a dot: information, not buttons.

const STATE_DOT: Record<ModuleInfo['state'], string> = {
  up: '#16a34a', down: '#dc2626', off: '#9ca3af', unknown: '#64748b',
}

const REPO = 'https://github.com/rbrackma/kids-tada/blob/main/'

export default function ModuleIntro({ icon, title, description, containers, modules }: {
  icon: string; title: string; description: string; containers: string[]; modules: ModuleInfo[]
}) {
  const t = useT()
  const mine = containers.map(name => modules.find(m => m.container === name)).filter((m): m is ModuleInfo => !!m)
  const allOff = mine.length > 0 && mine.every(m => m.state === 'off')
  const docs = mine.find(m => m.docs)?.docs
  const profiles = [...new Set(mine.map(m => m.profile).filter((p): p is string => !!p))]

  return (
    <header className="mb-4">
      <div className="flex items-center gap-3">
        <span
          aria-hidden="true"
          className="grid place-items-center w-12 h-12 rounded-2xl text-2xl shrink-0 bg-[rgb(var(--accent))] shadow-lg shadow-[rgb(var(--accent)/0.35)]"
        >
          {icon}
        </span>
        <div className="min-w-0">
          <h2 className="text-2xl font-extrabold text-white leading-tight">{title}</h2>
          {mine.length > 0 && (
            <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-white/70">
              {mine.map(m => (
                <span key={m.container} className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full" style={{ background: STATE_DOT[m.state] }} aria-hidden="true" />
                  <code className="font-mono">{m.container}</code>
                  <span className="text-white/55">· {t(`intro.state.${m.state}`)}</span>
                </span>
              ))}
            </div>
          )}
        </div>
      </div>
      <p className="mt-2 text-sm text-white/80 max-w-4xl"><WithFlags text={description} /></p>
      {allOff && (
        <p className="mt-3 rounded-2xl bg-black/25 ring-1 ring-white/10 px-4 py-3 text-sm text-white/90">
          {t('intro.off')}
          {profiles.length > 0 && (
            <>
              {' '}{t('intro.enable', { profiles: profiles.join(',') })}{' '}
              <code className="font-mono select-all">sudo docker compose up -d</code>.
            </>
          )}
          {docs && (
            <>
              {' '}<a href={`${REPO}${docs}`} target="_blank" rel="noreferrer" className="underline">{t('intro.guide')}</a>.
            </>
          )}
        </p>
      )}
    </header>
  )
}
