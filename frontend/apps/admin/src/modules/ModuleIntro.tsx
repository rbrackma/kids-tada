import { useT } from '../i18n'
import { Section, WithFlags } from '../ui'
import { ModuleInfo } from './ModulesPanel'

// The end of every main tab: what it is for, which containers make it up and whether they are on.
// Folded, because it is read once (ADR-0067). How to switch a module on is SetupNotice's job, at
// the top of the page.

const STATE_DOT: Record<ModuleInfo['state'], string> = {
  up: '#16a34a', down: '#dc2626', off: '#9ca3af', unknown: '#64748b',
}

export default function ModuleIntro({ tab, title, description, containers, modules }: {
  tab: string; title: string; description: string; containers: string[]; modules: ModuleInfo[]
}) {
  const t = useT()
  const mine = containers.map(name => modules.find(m => m.container === name)).filter((m): m is ModuleInfo => !!m)

  return (
    <div className="mt-8">
      <Section fold={`about.${tab}`} icon="ℹ️" title={title}>
        <p className="text-sm text-white/90"><WithFlags text={description} /></p>
        <ul className="mt-3 flex flex-col gap-1.5 text-xs text-white/85">
          {mine.map(m => (
            <li key={m.container} className="flex flex-wrap items-center gap-x-2">
              <span className="w-2.5 h-2.5 rounded-full" style={{ background: STATE_DOT[m.state] }} aria-hidden="true" />
              <code className="font-mono break-all">{m.container}</code>
              <span>· {t(`intro.state.${m.state}`)}</span>
            </li>
          ))}
        </ul>
      </Section>
    </div>
  )
}
