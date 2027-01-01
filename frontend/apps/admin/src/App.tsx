import { useCallback, useEffect, useState } from 'react'
import { LanguageContext, toLanguage, useLanguage, type Language, LANGUAGE_NAMES } from '@kids-tada/i18n'
import {
  API, ChildSummary, DEFAULT_SUPER_HERO_IMAGES, DOCS_ORIGIN, DeploymentBadge, RewardUnitContext, SuperHeroImages, VersionInfo,
  fetchVersion, unitIcon, useBackendDown,
} from './shared'
import { BottomNav, Flag, PageIntro, SideNav, SubNav, TabDef, useNavRoute } from './ui'
import { useT } from './i18n'
import { LANGUAGE_COUNTRY } from './main/system'
import { THEMES, themeStyle } from './theme'
import ModulesPanel, { problemColour, useModules } from './modules/ModulesPanel'
import { SchemaSection } from './main/system'
import { FaqList } from './main/faq'
import { InstallHint, InstallSection } from './main/install'
import { useLeftovers } from './modules/leftovers'
import ModuleIntro from './modules/ModuleIntro'
import SetupNotice, { FeatureId, featureState } from './modules/SetupNotice'
import { FAMILY_SUBS, SUB_ICONS, useMainModule, type MainSystemSub } from './main/MainModule'
import { SchoolChoice } from './main/values'
import { GradeSettingsManager, HomeworkModuleManager } from './homework/homework'
import ClassifyManager from './scans/ClassifyManager'
import MemoryPage from './modules/MemoryPage'
import DataPage from './modules/DataPage'
import RequirementsPage from './modules/RequirementsPage'
import StorageManager from './storage/StorageManager'
import { DialogHost } from './dialog'
import { LockGate } from './lock'

// Admin is made for a phone first (ADR-0067). Five main tabs, each with its own colour, in a bar
// under the thumb. « Aujourd'hui » opens first: what waits for a parent, and the day at a glance.
// « Famille » is the household, held by the main module. Then the optional modules, « École » and
// « Documents », greyed out while switched off, with the steps to switch them on at the top. Last
// « Système »: every container's state and the settings that concern all of Kids Tada.
// The ids are in the address (`#homework/school`), so they are English like the code; the names
// on screen are translated.

const NAV = {
  today: ['today'],
  family: FAMILY_SUBS,
  homework: ['school', 'grades'],
  documents: ['scans', 'rules', 'files'],
  system: ['children', 'security', 'language', 'faq', 'modules', 'memory', 'data', 'requirements', 'connections', 'offline', 'debug', 'install'] satisfies (MainSystemSub | 'faq' | 'modules' | 'memory' | 'data' | 'requirements' | 'install')[],
} as const
export type TabId = keyof typeof NAV
export type SubId = (typeof NAV)[TabId][number]

const TAB_ICONS: Record<TabId, string> = { today: '🏠', family: '👨‍👩‍👧', homework: '🎒', documents: '📄', system: '⚙️' }
const MORE_SUB_ICONS: Record<string, string> = {
  school: '🏫', grades: '🌟', scans: '🖨️', rules: '🧭', files: '🗂️', modules: '🧩', memory: '📈', data: '💾', requirements: '📏', faq: '❓', install: '📲',
}
// Reached from the links on the left (☰ on a phone), so it needs no tile.
const NO_TILE: SubId[] = ['install']

// What each optional sub-tab needs running. A main tab is switched off when all of its are.
const NEEDS: Partial<Record<SubId, FeatureId>> = {
  school: 'homework', grades: 'homework', scans: 'scans', rules: 'scans', files: 'files',
}

// The tabs' addresses were French at first (`#devoirs/school`): old links and bookmarks still land.
const FRENCH_TABS: Record<string, TabId> = {
  famille: 'family', devoirs: 'homework', systeme: 'system',
}

// Before ADR-0065 the first tab was `#principal`, and the settings were its `system` sub-tab.
// « Scans » and « Stockage » were two tabs until they became « Documents ». « Réglages » was the
// language and the code together, until « Sécurité » and strict mode for each child emptied it.
function legacyRoute(tab: string, sub: string): { tab: TabId; sub?: SubId } | null {
  if (tab === 'scans') return { tab: 'documents', sub: sub === 'rules' ? 'rules' : 'scans' }
  if (tab === 'stockage') return { tab: 'documents', sub: 'files' }
  if ((tab === 'system' || tab === 'systeme') && sub === 'settings') return { tab: 'system', sub: 'language' }
  if (tab in FRENCH_TABS) return { tab: FRENCH_TABS[tab], sub: sub as SubId }
  if (tab !== 'principal') return null
  if (sub === 'system') return { tab: 'system', sub: 'language' }
  return { tab: 'family', sub: sub as SubId }
}

// Which containers make up each tab — the dot on the tab is the worst state among them.
const CONTAINERS: Record<TabId, string[]> = {
  today: [],
  family: ['kids-tada-backend'],
  homework: ['kids-tada-school-pronote', 'kids-tada-school-schulmanager'],
  documents: [
    'kids-tada-scanner-scansnap', 'kids-tada-scanner-classifier',
    'kids-tada-storage', 'kids-tada-storage-onedrive-<id>',
  ],
  system: [],
}

// The kiosk and the documentation. On a computer they close the column on the left; on a phone they
// are behind « ☰ », so no page starts with four links (ADR-0067).
function Links({ onFaq, onInstall }: { onFaq: () => void; onInstall: () => void }) {
  const t = useT()
  const links: { href: string; icon: string; name: string }[] = [
    { href: `${window.location.protocol}//${window.location.hostname}:12345/`, icon: '📺', name: t('shell.kiosk') },
    { href: `${DOCS_ORIGIN}/doc-as-code-specifications/`, icon: '📐', name: t('shell.specifications') },
    { href: `${DOCS_ORIGIN}/doc-as-code-architecture/`, icon: '🏗️', name: t('shell.architecture') },
    { href: `${DOCS_ORIGIN}/doc-as-code-database/`, icon: '🗄️', name: t('shell.database') },
    { href: 'https://github.com/rbrackma/kids-tada', icon: '💻', name: t('shell.source') },
  ]
  return (
    <ul className="flex flex-col">
      <li>
        <button
          onClick={onFaq}
          className="w-full flex items-center gap-2.5 min-h-[2.75rem] px-2.5 rounded-lg text-sm text-left text-white hover:bg-white/10"
        >
          <span aria-hidden="true">❓</span>
          <span className="flex-1">{t('shell.faq')}</span>
        </button>
      </li>
      <li>
        <a href="#system/install" onClick={onInstall} className="flex items-center gap-2.5 min-h-[2.75rem] px-2.5 rounded-lg text-sm text-white hover:bg-white/10">
          <span aria-hidden="true">📲</span>
          <span className="flex-1">{t('install.title')}</span>
        </a>
      </li>
      {links.map(l => (
        <li key={l.href}>
          <a
            href={l.href} target="_blank" rel="noreferrer"
            className="flex items-center gap-2.5 min-h-[2.75rem] px-2.5 rounded-lg text-sm text-white hover:bg-white/10"
          >
            <span aria-hidden="true">{l.icon}</span>
            <span className="flex-1">{l.name}</span>
            <span aria-hidden="true" className="text-white/70 text-xs">↗</span>
          </a>
        </li>
      ))}
    </ul>
  )
}

export default function App() {
  const [children, setChildren] = useState<ChildSummary[]>([])
  const [rewardUnit, setRewardUnit] = useState('coin')
  const [language, setLanguage] = useState<Language>('fr')
  // The kiosk shows the sample child, or nobody: the first page asks for a real one.
  const [nobody, setNobody] = useState(false)

  const loadConfig = useCallback(() => {
    fetch(`${API}/config`)
      .then(r => r.json())
      .then(data => {
        const loaded: ChildSummary[] = (data.children ?? []).map((c: {
          id: string; name: string; color: string; coin_pool?: boolean; super_hero_enabled?: boolean
          super_hero_images?: Partial<SuperHeroImages>; on_main_screen?: boolean
        }) => ({
          id: c.id, name: c.name, color: c.color, coinPool: c.coin_pool ?? false,
          onMainScreen: c.on_main_screen ?? true,
          superHeroEnabled: c.super_hero_enabled ?? true,
          superHeroImages: { ...DEFAULT_SUPER_HERO_IMAGES, ...c.super_hero_images },
          coins: 0, coinsGainedToday: 0, coinsLostToday: 0,
        }))
        setChildren(loaded)
        setRewardUnit(data.reward_unit ?? 'coin')
        setLanguage(toLanguage(data.language))
        setNobody(data.demo === true || loaded.length === 0)
      })
      .catch(() => {})
  }, [])
  useEffect(loadConfig, [loadConfig])

  return (
    <LanguageContext.Provider value={language}>
    <RewardUnitContext.Provider value={unitIcon(rewardUnit)}>
      <LockGate>
        <Dashboard children={children} nobody={nobody} onChildrenChanged={loadConfig} onRewardUnitSaved={setRewardUnit} onLanguageSaved={setLanguage} />
      </LockGate>
    </RewardUnitContext.Provider>
    </LanguageContext.Provider>
  )
}

// Inside the language provider, so every text here follows the household language.
function Dashboard({ children, nobody, onChildrenChanged, onRewardUnitSaved, onLanguageSaved }: {
  children: ChildSummary[]; nobody: boolean; onChildrenChanged: () => void
  onRewardUnitSaved: (unit: string) => void; onLanguageSaved: (l: Language) => void
}) {
  const t = useT()
  const [backendVersion, setBackendVersion] = useState<VersionInfo | null>(null)
  const [adminVersion, setAdminVersion] = useState<VersionInfo | null>(null)
  const modules = useModules()
  const leftovers = useLeftovers()
  const route = useNavRoute<TabId, SubId>(NAV, legacyRoute)
  const main = useMainModule({ children, leftovers, onChildrenChanged, onRewardUnitSaved, onLanguageSaved, onOpen: sub => route.go('family', sub) })
  const [menuOpen, setMenuOpen] = useState(false)
  const backendDown = useBackendDown()

  // So the browser breaks words, and a screen reader reads them, in the household's language.
  const language = useLanguage()
  useEffect(() => { document.documentElement.lang = language }, [language])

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
  const open = (tab: TabId, sub?: SubId) => {
    const subs = NAV[tab] as readonly SubId[]
    route.go(tab, sub ?? (isOff(subs[0]) && !tabOff(tab) ? subs.find(s => !isOff(s)) : undefined))
    setMenuOpen(false)
  }

  const tabIds = Object.keys(NAV) as TabId[]
  const tabs: TabDef<TabId>[] = tabIds.map(id => ({
    id,
    icon: TAB_ICONS[id],
    label: t(`tabs.${id}`),
    accent: THEMES[id].accent,
    // Only a problem gets a dot: five green ones say nothing.
    dot: problemColour(modules.modules, id === 'system' ? modules.modules.map(m => m.container) : CONTAINERS[id]),
    badge: id === 'today' ? main.waiting : undefined,
    inactive: tabOff(id),
  }))

  const subTabs = (tab: TabId): TabDef<SubId>[] => (NAV[tab] as readonly SubId[]).map(id => ({
    id,
    icon: id === 'language' ? <Flag country={LANGUAGE_COUNTRY[language]} label={LANGUAGE_NAMES[language]} big /> : (SUB_ICONS as Record<string, string>)[id] ?? MORE_SUB_ICONS[id],
    label: t(`subs.${id}`),
    badge: main.badges[id],
    inactive: isOff(id),
  }))

  const tiles = (tab: TabId) => subTabs(tab).filter(s => !NO_TILE.includes(s.id))

  // Every tab and sub-tab stays mounted and is only hidden: the modules poll and keep half-typed
  // forms, and switching must not throw either away.
  const shown = (tab: TabId, sub?: SubId) =>
    route.tab === tab && (sub === undefined || route.sub === sub) ? '' : 'hidden'

  // At the very top of the page: the whole tab's features when none is on, else the open one's.
  const needed = [...new Set(
    (tabOff(route.tab) ? (NAV[route.tab] as readonly SubId[]) : [route.sub])
      .map(sub => NEEDS[sub]).filter((f): f is FeatureId => !!f),
  )]
  // Under a switched-off module there is nothing to show: hidden, not unmounted, like the tabs.
  const content = (tab: TabId, sub: SubId) => (isOff(sub) ? 'hidden' : shown(tab, sub))

  const subNav = (tab: TabId) => (
    <SubNav
      tabs={tiles(tab)} active={route.sub} onChange={sub => open(tab, sub)}
      label={t('shell.subNav', { tab: t(`tabs.${tab}`) })}
    />
  )
  // What the tab is and which containers it runs on: at the bottom, for whoever wonders.
  const about = (tab: Exclude<TabId, 'today'>) => (
    <ModuleIntro
      tab={tab} title={t('intro.about', { tab: t(`tabs.${tab}`) })} description={t(`intro.${tab}`)}
      containers={CONTAINERS[tab]} modules={modules.modules}
    />
  )
  const deployment = (
    <div className="flex flex-col gap-1 text-xs px-2.5">
      <DeploymentBadge label="kids-tada-backend" info={backendVersion} />
      <DeploymentBadge label="kids-tada-admin-ui" info={adminVersion} />
    </div>
  )
  // Only a word of warning: the page keeps what it has and goes on trying, as usual.
  const connection = (
    <p role="status" className="text-xs leading-tight font-semibold text-amber-300">
      {backendDown && <><span aria-hidden="true">⚠️ </span>{t('shell.backendDown')}</>}
    </p>
  )
  const single = NAV[route.tab].length < 2
  const pageIntro = <PageIntro text={t(`pageIntro.${route.sub}`)} />

  return (
    <div className="min-h-screen font-sans" style={themeStyle(THEMES[route.tab])}>
      <DialogHost />
      {/* Always in place, and always says where you are. A tap on it goes back up to the tiles. */}
      <header
        className="lg:hidden sticky top-0 z-30 bg-[#0d1424]/95 backdrop-blur border-b-4 border-[rgb(var(--accent))]"
        style={{ paddingTop: 'env(safe-area-inset-top)' }}
      >
        <div className="max-w-2xl mx-auto flex items-center gap-1 pl-4 pr-1.5">
          <h1 className="flex-1 min-w-0">
            <button
              onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
              className="w-full h-14 flex items-center gap-2.5 text-left text-white"
            >
              <span aria-hidden="true" className="text-2xl">{single ? TAB_ICONS[route.tab] : subTabs(route.tab).find(s => s.id === route.sub)?.icon}</span>
              <span className="min-w-0 leading-tight">
                {!single && <span className="block text-xs text-white/75">{t(`tabs.${route.tab}`)}</span>}
                <span className="block text-lg leading-6 font-extrabold truncate">{single ? t(`tabs.${route.tab}`) : t(`subs.${route.sub}`)}</span>
              </span>
            </button>
          </h1>
          <div className="max-w-[6.5rem] shrink-0 text-right">{connection}</div>
          <button
            onClick={() => setMenuOpen(o => !o)} aria-expanded={menuOpen} aria-label={t('shell.links')}
            className="w-12 h-12 grid place-items-center text-white text-2xl"
          >
            <span aria-hidden="true">{menuOpen ? '✕' : '☰'}</span>
          </button>
        </div>
        {menuOpen && (
          <nav aria-label={t('shell.links')} className="max-w-2xl mx-auto px-2 pb-3 flex flex-col gap-3 border-t border-white/15">
            <Links onFaq={() => open('system', 'faq')} onInstall={() => setMenuOpen(false)} />
            {deployment}
          </nav>
        )}
      </header>

      <div className="mx-auto max-w-2xl px-4 pt-4 pb-32 lg:max-w-6xl lg:px-6 lg:py-8 lg:grid lg:grid-cols-[15rem_minmax(0,1fr)] lg:gap-10">
        <aside className="hidden lg:flex flex-col gap-6 sticky top-8 self-start max-h-[calc(100vh-4rem)] overflow-y-auto pr-1">
          <div className="px-2.5 flex flex-col gap-1">
            <p className="text-xl font-extrabold text-white">{t('shell.title')}</p>
            {connection}
          </div>
          <SideNav
            tabs={tabs} subTabs={tiles} active={route.tab} activeSub={route.sub} onChange={open}
            label={t('shell.mainNav')}
          />
          <nav aria-label={t('shell.links')} className="border-t border-white/15 pt-3"><Links onFaq={() => open('system', 'faq')} onInstall={() => setMenuOpen(false)} /></nav>
          {deployment}
        </aside>

        <main className="min-w-0 lg:max-w-3xl">
          {/* Database behind the code after an update: on every page until it's done (ADR-0025) */}
          <SchemaSection />
          <SetupNotice features={needed} modules={modules.modules} />

          <div className={shown('today')}>
            {pageIntro}
            {nobody && (
              <a href="#system/children" className="card mb-5 flex items-center gap-3 border-l-8 border-amber-400">
                <span aria-hidden="true" className="text-3xl">👋</span>
                <span className="flex-1 min-w-0">
                  <span className="block text-base font-bold">{t('children.first')}</span>
                  <span className="block text-sm text-gray-700">{t('children.firstText')}</span>
                </span>
                <span aria-hidden="true" className="text-2xl text-gray-500">›</span>
              </a>
            )}
            {!nobody && <InstallHint />}
            {main.today}
          </div>

          <div className={shown('family')}>
            {subNav('family')}
            {pageIntro}
            {main.family.map(s => <div key={s.id} className={shown('family', s.id)}>{s.node}</div>)}
            {about('family')}
          </div>

          <div className={shown('homework')}>
            {!tabOff('homework') && subNav('homework')}
            {pageIntro}
            {/* Homework provider module — its own container, its own admin surface */}
            <div className={content('homework', 'school')}>
              <HomeworkModuleManager
                children={children}
                choice={modules.modules.some(m => m.container === 'kids-tada-school-schulmanager' && m.state !== 'off') && <SchoolChoice />}
              />
            </div>
            {/* Grades on the kiosk — backend-hosted policy, not module admin (ADR-0028) */}
            <div className={content('homework', 'grades')}><GradeSettingsManager /></div>
            {about('homework')}
          </div>

          <div className={shown('documents')}>
            {!tabOff('documents') && subNav('documents')}
            {pageIntro}
            {/* Scanned-document classification — its own container and admin surface (ADR-0034) */}
            <div className={isOff('scans') || route.sub === 'files' ? 'hidden' : ''}>
              <ClassifyManager children={children} sub={route.sub === 'rules' ? 'rules' : 'documents'} />
            </div>
            {/* Recently changed files in each child's synced folder (ADR-0038) */}
            <div className={content('documents', 'files')}><StorageManager children={children} /></div>
            {about('documents')}
          </div>

          <div className={shown('system')}>
            {subNav('system')}
            {pageIntro}
            <div className={shown('system', 'modules')}>
              <ModulesPanel
                modules={modules.modules} checkedAt={modules.checkedAt}
                unreachable={modules.unreachable} refreshing={modules.refreshing} onRefresh={modules.refresh} leftovers={leftovers}
              />
            </div>
            <div className={shown('system', 'memory')}><MemoryPage /></div>
            <div className={shown('system', 'data')}><DataPage /></div>
            <div className={shown('system', 'requirements')}><RequirementsPage /></div>
            {main.system.map(s => <div key={s.id} className={shown('system', s.id)}>{s.node}</div>)}
            <div className={shown('system', 'faq')}><FaqList /></div>
            <div className={shown('system', 'install')}><InstallSection /></div>
          </div>
        </main>
      </div>

      <BottomNav tabs={tabs} active={route.tab} onChange={tab => open(tab)} label={t('shell.mainNav')} />
    </div>
  )
}
