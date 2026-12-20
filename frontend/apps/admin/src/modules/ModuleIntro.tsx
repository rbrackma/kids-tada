import { WithFlags } from '../ui'
import { ModuleInfo } from './ModulesPanel'

// The line at the top of an optional module's tab: what it is, which containers make it up, and
// whether it is on. A new user opening "Scans" for the first time learns here that it needs two
// containers, and that neither is running yet, without having to read a guide first.

const STATE_TEXT: Record<ModuleInfo['state'], { label: string; className: string }> = {
  up: { label: 'en marche', className: 'bg-green-100 text-green-800' },
  down: { label: 'ne répond pas', className: 'bg-red-100 text-red-700' },
  off: { label: 'non activé', className: 'bg-gray-100 text-gray-600' },
  unknown: { label: 'non vérifiable', className: 'bg-slate-100 text-slate-600' },
}

const REPO = 'https://github.com/rbrackma/kids-tada/blob/main/'

export default function ModuleIntro({ title, description, containers, modules }: {
  title: string; description: string; containers: string[]; modules: ModuleInfo[]
}) {
  const mine = containers.map(name => modules.find(m => m.container === name)).filter((m): m is ModuleInfo => !!m)
  const allOff = mine.length > 0 && mine.every(m => m.state === 'off')
  const docs = mine.find(m => m.docs)?.docs
  const profiles = [...new Set(mine.map(m => m.profile).filter((p): p is string => !!p))]

  return (
    <div className="mb-5 rounded-2xl bg-white/10 px-4 py-3 text-sm text-white/90">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-bold text-white">{title}</span>
        {mine.map(m => (
          <span key={m.container} className="flex items-center gap-1.5">
            <code className="font-mono text-xs bg-black/25 px-1.5 py-0.5 rounded">{m.container}</code>
            <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${STATE_TEXT[m.state].className}`}>
              {STATE_TEXT[m.state].label}
            </span>
          </span>
        ))}
      </div>
      <p className="mt-1 text-white/80"><WithFlags text={description} /></p>
      {allOff && (
        <p className="mt-2 rounded-xl bg-black/25 px-3 py-2 text-white/90">
          Ce module n'est pas activé, il n'y a donc rien à voir ici pour l'instant.
          {profiles.length > 0 && (
            <>
              {' '}Pour l'activer : ajoute <code className="font-mono">{profiles.join(',')}</code> à{' '}
              <code className="font-mono">COMPOSE_PROFILES</code> dans <code className="font-mono">.env</code>, puis{' '}
              <code className="font-mono select-all">sudo docker compose up -d</code>.
            </>
          )}
          {docs && (
            <>
              {' '}<a href={`${REPO}${docs}`} target="_blank" rel="noreferrer" className="underline">Voir le guide</a>.
            </>
          )}
        </p>
      )}
    </div>
  )
}
