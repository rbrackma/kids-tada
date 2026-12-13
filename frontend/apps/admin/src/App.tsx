import { useEffect, useState } from 'react'
import { LanguageContext, toLanguage, type Language } from '@kids-tada/i18n'
import {
  API, ChildSummary, DEFAULT_SUPER_HERO_IMAGES, DOCS_ORIGIN, DeploymentBadge, RewardUnitContext, SuperHeroImages, VersionInfo,
  fetchVersion, unitIcon,
} from './shared'
import { TabBar, TabDef, useHashRoute } from './ui'
import ModulesPanel, { healthColour, useModules } from './modules/ModulesPanel'
import { SchemaSection } from './main/system'
import ModuleIntro from './modules/ModuleIntro'
import MainModule, { MAIN_SUBS } from './main/MainModule'
import { GradeSettingsManager, HomeworkModuleManager } from './homework/homework'
import ClassifyManager from './scans/ClassifyManager'
import StorageManager from './storage/StorageManager'

// The Admin is organised the way the system is: a status panel for every container at the top,
// then one tab per module (ADR-0043). The main module (kids-tada-backend) is the first tab and
// holds everything that is not an optional module: coins, incentives, GIFs, tasks, system.

const TABS = ['principal', 'devoirs', 'scans', 'stockage'] as const
type TabId = (typeof TABS)[number]
const SUBS = MAIN_SUBS.map(s => s.id)

// Which containers make up each tab — the dot on the tab is the worst state among them.
const CONTAINERS: Record<TabId, string[]> = {
  principal: ['kids-tada-backend'],
  devoirs: ['kids-tada-school-pronote', 'kids-tada-school-schulmanager'],
  scans: ['kids-tada-scanner-scansnap', 'kids-tada-scanner-classifier'],
  stockage: ['kids-tada-storage', 'kids-tada-storage-onedrive-<id>'],
}

export default function App() {
  const [children, setChildren] = useState<ChildSummary[]>([])
  const [rewardUnit, setRewardUnit] = useState('coin')
  const [language, setLanguage] = useState<Language>('fr')
  const [backendVersion, setBackendVersion] = useState<VersionInfo | null>(null)
  const [adminVersion, setAdminVersion] = useState<VersionInfo | null>(null)
  const modules = useModules()
  const route = useHashRoute<TabId, (typeof SUBS)[number]>(TABS, SUBS)

  useEffect(() => {
    fetchVersion(`${API}/version`).then(setBackendVersion)
    fetchVersion('/version.json').then(setAdminVersion)
  }, [])

  useEffect(() => {
    fetch(`${API}/config`)
      .then(r => r.json())
      .then(data => {
        const loaded: ChildSummary[] = (data.children ?? []).map((c: {
          id: string; name: string; color: string; coin_pool?: boolean; super_hero_enabled?: boolean
          super_hero_images?: Partial<SuperHeroImages>
        }) => ({
          id: c.id, name: c.name, color: c.color, coinPool: c.coin_pool ?? false,
          superHeroEnabled: c.super_hero_enabled ?? true,
          superHeroImages: { ...DEFAULT_SUPER_HERO_IMAGES, ...c.super_hero_images },
          coins: 0, coinsGainedToday: 0, coinsLostToday: 0,
        }))
        setChildren(loaded)
        setRewardUnit(data.reward_unit ?? 'coin')
        setLanguage(toLanguage(data.language))
      })
      .catch(() => {})
  }, [])

  const rewardUnitIcon = unitIcon(rewardUnit)

  const tabs: TabDef<TabId>[] = ([
    { id: 'principal', label: 'Principal', icon: '🏠', hint: 'pièces · incitations · GIFs · tâches' },
    { id: 'devoirs', label: 'Devoirs', icon: '📚', hint: 'Pronote · Schulmanager' },
    { id: 'scans', label: 'Scans', icon: '🖨️', hint: 'scanner + classement' },
    { id: 'stockage', label: 'Stockage', icon: '☁️', hint: 'OneDrive · fichiers récents' },
  ] as const).map(tab => ({ ...tab, dot: healthColour(modules.modules, CONTAINERS[tab.id]) }))

  // Every tab stays mounted and is only hidden: the modules poll and keep half-typed forms, and
  // switching tab must not throw either away.
  const visible = (id: TabId) => (route.tab === id ? '' : 'hidden')

  return (
    <LanguageContext.Provider value={language}>
    <RewardUnitContext.Provider value={rewardUnitIcon}>
    <div className="min-h-screen p-6 font-sans">
      <div className="flex items-center justify-between mb-2">
        <h1 className="text-2xl font-extrabold text-white">🏠 Kids Tada — Admin</h1>
      </div>

      <nav className="flex gap-4 text-xs text-white/70 mb-6">
        <a
          href={`${window.location.protocol}//${window.location.hostname}:12345/`}
          target="_blank" rel="noreferrer"
          className="hover:text-white hover:underline"
        >
          📺 Écran kiosque
        </a>
        <a
          href="https://github.com/rbrackma/kids-tada"
          target="_blank" rel="noreferrer"
          className="hover:text-white hover:underline"
        >
          💻 Code source
        </a>
        <a
          href={`${DOCS_ORIGIN}/doc-as-code-architecture/`}
          target="_blank" rel="noreferrer"
          className="hover:text-white hover:underline"
        >
          📐 Architecture technique
        </a>
        <a
          href={`${DOCS_ORIGIN}/doc-as-code-specifications/`}
          target="_blank" rel="noreferrer"
          className="hover:text-white hover:underline"
        >
          📋 Flux fonctionnels
        </a>
      </nav>

      {/* Database behind the code after an update: on every page until it's done (ADR-0025) */}
      <SchemaSection />

      <ModulesPanel
        modules={modules.modules} checkedAt={modules.checkedAt}
        unreachable={modules.unreachable} refreshing={modules.refreshing} onRefresh={modules.refresh}
      />

      <div className="mb-5">
        <TabBar tabs={tabs} active={route.tab} onChange={tab => route.go(tab)} label="Modules" />
      </div>

      <div className={visible('principal')}>
        <MainModule
          children={children}
          sub={route.sub}
          onSubChange={sub => route.go('principal', sub)}
          onRewardUnitSaved={setRewardUnit}
          onLanguageSaved={setLanguage}
        />
      </div>

      <div className={visible('devoirs')}>
        <ModuleIntro
          title="Devoirs"
          description="Les devoirs, l'emploi du temps et les notes viennent de Pronote ou de Schulmanager, par le module école. Les règles des notes sont gardées par le module principal."
          containers={CONTAINERS.devoirs} modules={modules.modules}
        />
        {/* Homework provider module — its own container, its own admin surface */}
        <HomeworkModuleManager />
        {/* Grades on the kiosk — backend-hosted policy, not module admin (ADR-0028) */}
        <GradeSettingsManager />
      </div>

      <div className={visible('scans')}>
        <ModuleIntro
          title="Scans"
          description="Le scanner produit un PDF, le classement propose l'enfant et la matière, et l'enfant valide sur le kiosque. Deux conteneurs, qui se partagent un dossier du NAS."
          containers={CONTAINERS.scans} modules={modules.modules}
        />
        {/* Scanned-document classification — its own container and admin surface (ADR-0034) */}
        <ClassifyManager children={children} />
      </div>

      <div className={visible('stockage')}>
        <ModuleIntro
          title="Stockage"
          description="Chaque enfant a un dossier synchronisé avec son OneDrive. L'observateur montre ici ce qui y a été ajouté, modifié ou supprimé."
          containers={CONTAINERS.stockage} modules={modules.modules}
        />
        {/* Recently changed files in each child's synced folder — optional, hidden when its container is off (ADR-0038) */}
        <StorageManager children={children} />
      </div>

      {/* Deployment info — confirms which image/version Watchtower actually deployed */}
      <footer className="mt-8 pt-4 border-t border-white/15 flex flex-wrap gap-x-6 gap-y-1 text-xs">
        <DeploymentBadge label="kids-tada-backend" info={backendVersion} />
        <DeploymentBadge label="kids-tada-admin-ui" info={adminVersion} />
      </footer>
    </div>
    </RewardUnitContext.Provider>
    </LanguageContext.Provider>
  )
}
