import { ConnectionCard, GuideQr, guideUrl } from './ConnectionCard'
import { useT, type Key } from './i18n'

// A module that needs a parent and has no card of its own in ⚙️ (ADR-0078): what is wrong, where to
// put it right in Admin, in words (no link into Admin on a child's screen, ADR-0049), and the guide
// as a QR code. The backend sends codes only.

export type ModuleProblem = { container: string; docs: string | null; code: string | null }

const MODULES: Record<string, { icon: string; name: Key; place: Key }> = {
  'kids-tada-school-pronote': { icon: '🏫', name: 'problems.names.pronote', place: 'problems.places.school' },
  'kids-tada-school-schulmanager': { icon: '🏫', name: 'problems.names.schulmanager', place: 'problems.places.school' },
  'kids-tada-scanner-scansnap': { icon: '🖨️', name: 'problems.names.scanner', place: 'problems.places.modules' },
  'kids-tada-scanner-classifier': { icon: '🗂️', name: 'problems.names.classifier', place: 'problems.places.modules' },
  'kids-tada-storage': { icon: '☁️', name: 'problems.names.storage', place: 'problems.places.modules' },
  'kids-tada-familylink': { icon: '📱', name: 'problems.names.familyLink', place: 'problems.places.familyLink' },
  'kids-tada-steam': { icon: '🎮', name: 'problems.names.steam', place: 'problems.places.steam' },
  'kids-tada-familysafety': { icon: '💻', name: 'problems.names.familySafety', place: 'problems.places.familySafety' },
}
const TEXTS = [
  'no_answer', 'no_child_linked', 'school_login_broken', 'school_no_login', 'kiosk_reads_pronote', 'scan_dir_missing',
  'storage_root_missing', 'scanner_stuck',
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
  const place = t(m && !ON_THE_NAS.includes(code) ? m.place : 'problems.places.modules')
  return (
    <ConnectionCard
      icon={m?.icon ?? '🧩'} name={m ? t(m.name) : problem.container} status={`⚠️ ${t(`problems.${code}.what`)}`} alert
      intro={t('problems.intro')} howTo={t('problems.howTo')}
      steps={[t('problems.open', { place }), t(`problems.${code}.do`), t('problems.wait')]}
    >
      <GuideQr url={guideUrl((problem.docs ?? 'docs/how-to/get-started.md').replace(/^docs\//, ''))} />
    </ConnectionCard>
  )
}
