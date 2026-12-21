import { ReactNode, useEffect, useState } from 'react'
import { LanguageContext, toLanguage, type Language } from '@kids-tada/i18n'
import {
  API, ChildSummary, DEFAULT_SUPER_HERO_IMAGES, DOCS_ORIGIN, DeploymentBadge, RewardUnitContext, SuperHeroImages, VersionInfo,
  fetchVersion, unitIcon,
} from './shared'
import { MainNav, SubNav, TabDef, useNavRoute } from './ui'
import { useT } from './i18n'
import { THEMES, themeStyle } from './theme'
import ModulesPanel, { healthColour, useModules } from './modules/ModulesPanel'
import { SchemaSection } from './main/system'
import ModuleIntro from './modules/ModuleIntro'
import SetupNotice, { FeatureId, featureState } from './modules/SetupNotice'
import { FAMILY_SUBS, MAIN_SYSTEM_SUBS, SUB_ICONS, useMainModule } from './main/MainModule'
import { GradeSettingsManager, HomeworkModuleManager } from './homework/homework'
import ClassifyManager from './scans/ClassifyManager'
import StorageManager from './storage/StorageManager'

// The Admin is four main tabs, each with its own colour and its sub-tabs (ADR-0065). The first
// two are always on: « Famille » is the household's day, held by the main module, and « Système »
// is the state of every container plus the settings that concern all of Kids Tada. Then the
// optional modules: « Devoirs », and « Documents » (the scans and the OneDrive folders). Those
// are greyed out while switched off, with the steps to switch them on at the top.
// The ids are in the address (`#homework/school`), so they are English like the code; the names
// on screen are translated.

const NAV = {
  family: FAMILY_SUBS,
  system: ['modules', ...MAIN_SYSTEM_SUBS],
  homework: ['school', 'grades'],
  documents: ['scans', 'rules', 'files'],
} as const
type TabId = keyof typeof NAV
type SubId = (typeof NAV)[TabId][number]

const TAB_ICONS: Record<TabId, string> = { family: '👨‍👩‍👧', system: '🧩', homework: '📚', documents: '📄' }
const MORE_SUB_ICONS: Record<string, string> = {
  school: '🏫', grades: '🌟', scans: '🖨️', rules: '🧭', files: '🗂️', modules: '🧩',
}

// What each optional sub-tab needs running. A main tab is switched off when all of its are.
const NEEDS: Partial<Record<SubId, FeatureId>> = {
  school: 'homework', grades: 'homework', scans: 'scans', rules: 'scans', files: 'files',
}

// The tabs' addresses were French at first (`#devoirs/school`): old links and bookmarks still land.
const FRENCH_TABS: Record<string, TabId> = {
  famille: 'family', devoirs: 'homework', systeme: 'system',
}

// Before ADR-0065 the first tab was `#principal`, and the settings were its `system` sub-tab.
// « Scans » and « Stockage » were two tabs until they became « Documents ».
function legacyRoute(tab: string, sub: string): { tab: TabId; sub?: SubId } | null {
  if (tab === 'scans') return { tab: 'documents', sub: sub === 'rules' ? 'rules' : 'scans' }
  if (tab === 'stockage') return { tab: 'documents', sub: 'files' }
  if (tab in FRENCH_TABS) return { tab: FRENCH_TABS[tab], sub: sub as SubId }
  if (tab !== 'principal') return null
  if (sub === 'system') return { tab: 'system', sub: 'language' }
  return { tab: 'family', sub: sub as SubId }
}

// Which containers make up each tab — the dot on the tab is the worst state among them.
const CONTAINERS: Record<TabId, string[]> = {
  family: ['kids-tada-backend'],
  homework: ['kids-tada-school-pronote', 'kids-tada-school-schulmanager'],
  documents: [
    'kids-tada-scanner-scansnap', 'kids-tada-scanner-classifier',
    'kids-tada-storage', 'kids-tada-storage-onedrive-<id>',
  ],
  system: [],
}

// The links at the top: the same white, rounded, bold buttons as the kiosk's (ADR-0065).
function LinkButton({ href, icon, children }: { href: string; icon: string; children: ReactNode }) {
  return (
    <a
      href={href} target="_blank" rel="noreferrer"
      className="flex items-center gap-2 px-3 py-2 sm:px-4 sm:py-2.5 rounded-2xl bg-white text-gray-900 whitespace-nowrap
        text-[13px] sm:text-sm font-bold shadow-lg border-2 border-transparent hover:border-[rgb(var(--accent))] active:scale-95 transition-all"
    >
      <span aria-hidden="true" className="text-lg leading-none">{icon}</span>
      <span className="flex-1">{children}</span>
      <span aria-hidden="true" className="text-gray-400 text-xs">↗</span>
    </a>
  )
}

export default function App() {
  const [children, setChildren] = useState<ChildSummary[]>([])
  const [rewardUnit, setRewardUnit] = useState('coin')
  const [language, setLanguage] = useState<Language>('fr')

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

  return (
    <LanguageContext.Provider value={language}>
    <RewardUnitContext.Provider value={unitIcon(rewardUnit)}>
      <Dashboard children={children} onRewardUnitSaved={setRewardUnit} onLanguageSaved={setLanguage} />
    </RewardUnitContext.Provider>
    </LanguageContext.Provider>
  )
}

// Inside the language provider, so every text here follows the household language.
function Dashboard({ children, onRewardUnitSaved, onLanguageSaved }: {
  children: ChildSummary[]; onRewardUnitSaved: (unit: string) => void; onLanguageSaved: (l: Language) => void
}) {
  const t = useT()
  const [backendVersion, setBackendVersion] = useState<VersionInfo | null>(null)
  const [adminVersion, setAdminVersion] = useState<VersionInfo | null>(null)
  const modules = useModules()
  const route = useNavRoute<TabId, SubId>(NAV, legacyRoute)
  const main = useMainModule({ children, onRewardUnitSaved, onLanguageSaved })

  useEffect(() => {
    fetchVersion(`${API}/version`).then(setBackendVersion)
    fetchVersion('/version.json').then(setAdminVersion)
  }, [])

  const isOff = (sub: SubId) => {
    const feature = NEEDS[sub]
    return feature !== undefined && featureState(feature, modules.modules) === 'off'
  }
  const tabOff = (tab: TabId) => (NAV[tab] as readonly SubId[]).every(isOff)

  // Opening a tab lands on something that works when it can: with only OneDrive switched on,
  // « Documents » opens on the recent files, not on the greyed-out scans.
  const openTab = (tab: TabId) => {
    const subs = NAV[tab] as readonly SubId[]
    route.go(tab, isOff(subs[0]) && !tabOff(tab) ? subs.find(s => !isOff(s)) : undefined)
  }

  const tabIds = Object.keys(NAV) as TabId[]
  const tabs: TabDef<TabId>[] = tabIds.map(id => ({
    id,
    icon: TAB_ICONS[id],
    label: t(`tabs.${id}.label`),
    hint: t(`tabs.${id}.hint`),
    accent: THEMES[id].accent,
    dot: healthColour(modules.modules, id === 'system' ? modules.modules.map(m => m.container) : CONTAINERS[id]),
    badge: id === 'family' ? main.gifsPending : undefined,
    inactive: tabOff(id),
  }))

  const subTabs = (tab: TabId): TabDef<SubId>[] => (NAV[tab] as readonly SubId[]).map(id => ({
    id,
    icon: (SUB_ICONS as Record<string, string>)[id] ?? MORE_SUB_ICONS[id],
    label: t(`subs.${id}.label`),
    hint: t(`subs.${id}.hint`),
    badge: id === 'gifs' ? main.gifsPending : undefined,
    inactive: isOff(id),
  }))

  // Every tab and sub-tab stays mounted and is only hidden: the modules poll and keep half-typed
  // forms, and switching must not throw either away.
  const shown = (tab: TabId, sub?: SubId) =>
    route.tab === tab && (sub === undefined || route.sub === sub) ? '' : 'hidden'

  const intro = (tab: TabId) => (
    <ModuleIntro
      icon={TAB_ICONS[tab]} title={t(`tabs.${tab}.label`)} description={t(`intro.${tab}`)}
      containers={CONTAINERS[tab]} modules={modules.modules}
    />
  )

  // At the very top of the page: the whole tab's features when none is on, else the open one's.
  const needed = [...new Set(
    (tabOff(route.tab) ? (NAV[route.tab] as readonly SubId[]) : [route.sub])
      .map(sub => NEEDS[sub]).filter((f): f is FeatureId => !!f),
  )]
  // Under a switched-off module there is nothing to show: hidden, not unmounted, like the tabs.
  const content = (tab: TabId, sub: SubId) => (isOff(sub) ? 'hidden' : shown(tab, sub))

  const subNav = (tab: TabId) => (
    <div className="mb-5">
      <SubNav
        tabs={subTabs(tab)} active={route.sub} onChange={sub => route.go(tab, sub)}
        label={t('shell.subNav', { tab: t(`tabs.${tab}.label`) })}
      />
    </div>
  )

  return (
    <div
      className="min-h-screen font-sans transition-[background] duration-500 pb-24 md:pb-8"
      style={themeStyle(THEMES[route.tab])}
    >
      <div className="max-w-7xl mx-auto px-4 pt-5 md:px-6 md:pt-6">
        <header className="flex flex-col gap-3 mb-5">
          <h1 className="text-2xl md:text-3xl font-extrabold text-white tracking-tight">🏠 {t('shell.title')}</h1>
          <nav aria-label={t('shell.links')} className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap sm:gap-2.5">
            <LinkButton href={`${window.location.protocol}//${window.location.hostname}:12345/`} icon="📺">
              {t('shell.kiosk')}
            </LinkButton>
            <LinkButton href="https://github.com/rbrackma/kids-tada" icon="💻">{t('shell.source')}</LinkButton>
            <LinkButton href={`${DOCS_ORIGIN}/doc-as-code-architecture/`} icon="🏗️">{t('shell.architecture')}</LinkButton>
            <LinkButton href={`${DOCS_ORIGIN}/doc-as-code-specifications/`} icon="📐">{t('shell.specifications')}</LinkButton>
          </nav>
        </header>

        <div className="mb-6">
          <MainNav tabs={tabs} active={route.tab} onChange={openTab} label={t('shell.mainNav')} />
        </div>

        {/* Database behind the code after an update: on every page until it's done (ADR-0025) */}
        <SchemaSection />

        <main>
          <SetupNotice features={needed} modules={modules.modules} />

          <div className={shown('family')}>
            {intro('family')}
            {main.banner}
            {subNav('family')}
            {main.family.map(s => <div key={s.id} className={shown('family', s.id)}>{s.node}</div>)}
          </div>

          <div className={shown('homework')}>
            {intro('homework')}
            {!tabOff('homework') && subNav('homework')}
            {/* Homework provider module — its own container, its own admin surface */}
            <div className={content('homework', 'school')}><HomeworkModuleManager /></div>
            {/* Grades on the kiosk — backend-hosted policy, not module admin (ADR-0028) */}
            <div className={content('homework', 'grades')}><GradeSettingsManager /></div>
          </div>

          <div className={shown('documents')}>
            {intro('documents')}
            {!tabOff('documents') && subNav('documents')}
            {/* Scanned-document classification — its own container and admin surface (ADR-0034) */}
            <div className={isOff('scans') || route.sub === 'files' ? 'hidden' : ''}>
              <ClassifyManager children={children} sub={route.sub === 'rules' ? 'rules' : 'documents'} />
            </div>
            {/* Recently changed files in each child's synced folder (ADR-0038) */}
            <div className={content('documents', 'files')}><StorageManager children={children} /></div>
          </div>

          <div className={shown('system')}>
            {intro('system')}
            {subNav('system')}
            <div className={shown('system', 'modules')}>
              <ModulesPanel
                modules={modules.modules} checkedAt={modules.checkedAt}
                unreachable={modules.unreachable} refreshing={modules.refreshing} onRefresh={modules.refresh}
              />
            </div>
            {main.system.map(s => <div key={s.id} className={shown('system', s.id)}>{s.node}</div>)}
          </div>
        </main>

        {/* Deployment info — confirms which image/version Watchtower actually deployed */}
        <footer className="mt-8 pt-4 border-t border-white/15 flex flex-wrap gap-x-6 gap-y-1 text-xs">
          <DeploymentBadge label="kids-tada-backend" info={backendVersion} />
          <DeploymentBadge label="kids-tada-admin-ui" info={adminVersion} />
        </footer>
      </div>
    </div>
  )
}
