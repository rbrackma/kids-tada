import { ConnectionCard, GuideQr, guideUrl } from './ConnectionCard'
import { useT, type Key } from './i18n'

// A module that needs a parent and has no card of its own in ⚙️ (ADR-0078): what is wrong, where to
// put it right in Admin, in words (no link into Admin on a child's screen, ADR-0049), and the guide
// as a QR code. The backend sends codes only.

export type ModuleProblem = { container: string; docs: string | null; code: string | null }

// Every module of the backend's REGISTRY has a line here (test_modules.py checks it).
export const MODULES: Record<string, { icon: string; name: Key; place: Key; what: Key }> = {
  'kids-tada-school-pronote': { icon: '🏫', name: 'problems.names.pronote', what: 'help.modules.what.pronote', place: 'problems.places.school' },
  'kids-tada-school-schulmanager': { icon: '🏫', name: 'problems.names.schulmanager', what: 'help.modules.what.schulmanager', place: 'problems.places.school' },
  'kids-tada-scanner-scansnap': { icon: '🖨️', name: 'problems.names.scanner', what: 'help.modules.what.scanner', place: 'problems.places.modules' },
  'kids-tada-scanner-classifier': { icon: '🗂️', name: 'problems.names.classifier', what: 'help.modules.what.classifier', place: 'problems.places.modules' },
  'kids-tada-storage': { icon: '☁️', name: 'problems.names.storage', what: 'help.modules.what.storage', place: 'problems.places.modules' },
  'kids-tada-familylink': { icon: '📱', name: 'problems.names.familyLink', what: 'help.modules.what.familyLink', place: 'problems.places.familyLink' },
  'kids-tada-steam': { icon: '🎮', name: 'problems.names.steam', what: 'help.modules.what.steam', place: 'problems.places.steam' },
  'kids-tada-familysafety': { icon: '💻', name: 'problems.names.familySafety', what: 'help.modules.what.familySafety', place: 'problems.places.familySafety' },
}
const TEXTS = [
  'no_answer', 'no_child_linked', 'school_login_broken', 'school_no_login', 'kiosk_reads_pronote', 'scan_dir_missing',
  'storage_root_missing', 'scanner_stuck', 'sign_in_left',
] as const
type TextCode = (typeof TEXTS)[number]
const isText = (code: string | null): code is TextCode => (TEXTS as readonly string[]).includes(code ?? '')
// Put right on the NAS, with the commands Admin shows.
const ON_THE_NAS: TextCode[] = ['no_answer', 'scan_dir_missing', 'storage_root_missing', 'scanner_stuck']

// A sign-in that ended has its own card, with its own steps. Down, that card can't help: this one does.
export const hasItsOwnCard = (p: ModuleProblem) => p.code !== null && !isText(p.code)

export function ModuleProblemCard({ problem }: { problem: ModuleProblem }) {
  const t = useT()
  const m = MODULES[problem.container]
  const code = isText(problem.code) ? problem.code : 'no_answer'
  // Switched off, its sign-in still saved (ADR-0089). Erased from Admin only: a child reads this screen.
  const left = code === 'sign_in_left'
  const place = t(left ? 'problems.places.today' : m && !ON_THE_NAS.includes(code) ? m.place : 'problems.places.modules')
  return (
    <ConnectionCard
      icon={m?.icon ?? '🧩'} name={m ? t(m.name) : problem.container} status={`${left ? '🔑' : '⚠️'} ${t(`problems.${code}.what`)}`} alert
      intro={t('problems.intro')} howTo={t(left ? 'problems.howToDecide' : 'problems.howTo')}
      steps={[t('problems.open', { place }), t(`problems.${code}.do`), t('problems.wait')]}
    >
      <GuideQr url={guideUrl((problem.docs ?? 'docs/how-to/get-started.md').replace(/^docs\//, ''))} />
    </ConnectionCard>
  )
}
