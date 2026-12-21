import { useT } from '../i18n'
import { WithFlags } from '../ui'
import { ModuleInfo } from './ModulesPanel'

// The big sign at the top of a main tab whose module isn't working (ADR-0065, amended): what is
// off, and the steps that switch it on. The tab stays visible, greyed out, so a parent knows the
// feature exists. An optional module is either off (never switched on) or down (switched on, not
// answering): two different problems, so two different signs.

export type FeatureId = 'homework' | 'scans' | 'files'
type OptionId = 'pronote' | 'schulmanager' | 'scans' | 'files'
type Option = { id: OptionId; env: string[]; docs: string }

// `containers`: one of them answering is enough for the feature to have something to show.
// `options`: the ways to switch it on, with the lines .env needs. Values to fill in stay "...".
const FEATURES: Record<FeatureId, { containers: string[]; options: Option[] }> = {
  homework: {
    containers: ['kids-tada-school-pronote', 'kids-tada-school-schulmanager'],
    options: [
      {
        id: 'pronote', docs: 'docs/how-to/enable-homework.md',
        env: [
          'PRONOTE_CHILD_1_ID=child1', 'PRONOTE_CHILD_1_NAME=...', 'PRONOTE_CHILD_1_URL=...',
          'PRONOTE_CHILD_1_EDUCONNECT_USERNAME=...', 'PRONOTE_CHILD_1_EDUCONNECT_PASSWORD=...',
          'PRONOTE_CHILD_1_TYPE_USER=eleve',
        ],
      },
      {
        id: 'schulmanager', docs: 'docs/how-to/enable-schulmanager.md',
        env: [
          'COMPOSE_PROFILES=schulmanager', 'SCHOOL_MODULE_URL=http://kids-tada-school-schulmanager:8006',
          'SCHULMANAGER_CHILD_1_ID=child1', 'SCHULMANAGER_CHILD_1_NAME=...',
          'SCHULMANAGER_CHILD_1_EMAIL=...', 'SCHULMANAGER_CHILD_1_PASSWORD=...',
        ],
      },
    ],
  },
  scans: {
    containers: ['kids-tada-scanner-classifier'],
    options: [{
      id: 'scans', docs: 'docs/how-to/enable-scanning.md',
      env: ['COMPOSE_PROFILES=scan,classify', 'DOCUMENTS_PROVIDER_URL=http://kids-tada-scanner-classifier:8002'],
    }],
  },
  files: {
    containers: ['kids-tada-storage'],
    options: [{
      id: 'files', docs: 'docs/how-to/enable-storage.md',
      env: [
        'COMPOSE_FILE=compose.yml:compose.storage.yml', 'COMPOSE_PROFILES=storage',
        'STORAGE_UID=...', 'STORAGE_GID=...', 'STORAGE_ENGINE_DIR=...', 'STORAGE_CHILD1_REMOTE=...',
      ],
    }],
  },
}

export type FeatureState = 'on' | 'down' | 'off'

// 'on' until the backend has answered: a tab must not flash grey while the page loads.
export function featureState(feature: FeatureId, modules: ModuleInfo[]): FeatureState {
  const mine = modules.filter(m => FEATURES[feature].containers.includes(m.container))
  if (mine.length === 0 || mine.some(m => m.state === 'up' || m.state === 'unknown')) return 'on'
  return mine.some(m => m.state === 'down') ? 'down' : 'off'
}

const REPO = 'https://github.com/rbrackma/kids-tada/blob/main/'

function Code({ lines }: { lines: string[] }) {
  return (
    <pre className="mt-1.5 rounded-xl bg-gray-900 text-gray-100 text-xs px-3 py-2 overflow-x-auto select-all">{lines.join('\n')}</pre>
  )
}

function OffOption({ option }: { option: Option }) {
  const t = useT()
  return (
    <div className="min-w-0 rounded-2xl bg-white text-gray-900 px-4 py-3 shadow">
      <h4 className="font-bold"><WithFlags text={t(`setup.options.${option.id}.title`)} /></h4>
      <p className="text-sm text-gray-600">{t(`setup.options.${option.id}.what`)}</p>
      <ol className="mt-2 list-decimal pl-5 space-y-2 text-sm">
        <li>
          {t('setup.stepGuide')}{' '}
          <a href={`${REPO}${option.docs}`} target="_blank" rel="noreferrer" className="font-semibold text-blue-700 underline">
            {t('setup.guide')} ↗
          </a>
        </li>
        <li>
          {t('setup.stepEnv')}
          <Code lines={option.env} />
          {option.env.some(line => line.startsWith('COMPOSE_PROFILES=')) && (
            <p className="mt-1 text-xs text-gray-600">{t('setup.stepProfiles')}</p>
          )}
        </li>
        <li>
          {t('setup.stepStart')}
          <Code lines={['sudo docker compose up -d']} />
        </li>
        <li>{t('setup.stepWait')}</li>
      </ol>
    </div>
  )
}

export default function SetupNotice({ features, modules }: { features: FeatureId[]; modules: ModuleInfo[] }) {
  const t = useT()
  const off = features.filter(f => featureState(f, modules) === 'off')
  const down = features.filter(f => featureState(f, modules) === 'down')
  const stopped = modules.filter(
    m => m.state === 'down' && down.some(f => FEATURES[f].containers.includes(m.container)),
  )
  const options = off.flatMap(f => FEATURES[f].options)

  return (
    <>
      {down.length > 0 && (
        <section role="alert" className="mb-5 rounded-3xl bg-red-600 text-white px-4 py-4 md:px-6 md:py-5 shadow-lg">
          <h3 className="text-xl md:text-2xl font-extrabold">
            🔴 {t('setup.downTitle', { name: down.map(f => t(`setup.features.${f}`)).join(' + ') })}
          </h3>
          <p className="mt-1 text-sm">{t('setup.downLead')}</p>
          <Code lines={['sudo docker compose up -d']} />
          <p className="mt-3 text-sm">{t('setup.downLogs')}</p>
          <Code lines={stopped.map(m => `sudo docker logs --tail 50 ${m.container}`)} />
        </section>
      )}
      {off.length > 0 && (
        <section role="status" className="mb-5 rounded-3xl bg-amber-400 text-amber-950 px-4 py-4 md:px-6 md:py-5 shadow-lg">
          <h3 className="text-xl md:text-2xl font-extrabold">
            ⚠️ {t('setup.offTitle', { name: off.map(f => t(`setup.features.${f}`)).join(' + ') })}
          </h3>
          <p className="mt-1 text-sm">{t(options.length > 1 ? 'setup.offLeadMany' : 'setup.offLead')}</p>
          <div className={`mt-3 grid gap-3 ${options.length > 1 ? 'md:grid-cols-2' : ''}`}>
            {options.map(o => <OffOption key={o.id} option={o} />)}
          </div>
        </section>
      )}
    </>
  )
}
