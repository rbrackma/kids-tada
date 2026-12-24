// First-run onboarding on the kiosk (ADR-0056): the Welcome screen while no child is set up,
// the live "Next steps" checklist, the ❓ Help overlay that keeps it reachable afterwards, and
// the card that explains an empty child column. Everything here is read-only and holds no
// secret (ADR-0049): list titles at most, never a task, a token or a path.
import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import type { FaqPage } from '@kids-tada/i18n'
import Faq from './Faq'
import { HelpAsk, HelpModules } from './HelpModules'
import { LinkQrCode } from './HomeworkLinks'
import { useT } from './i18n'

const REPO = 'https://github.com/rbrackma/kids-tada'
export const GUIDE_URL = `${REPO}/blob/main/docs/how-to/get-started.md`
const CONTRIBUTING_URL = `${REPO}/blob/main/CONTRIBUTING.md`
const STATUS_REFRESH_MS = 30_000
const HELP_POINTER_KEY = 'help_pointer_seen'

// The doc-as-code pages are served by the Admin container, on the same host as the kiosk.
function docPageUrl(page: string): string {
  return `${window.location.protocol}//${window.location.hostname}:9999/${page}/`
}

// ─── Why a column is empty ────────────────────────────────────────────────────

export type TaskSetup = {
  state: string; matchRule: string; listsSeen: string[]; matchedLists: string[]; closest: string | null
}

/** From the backend's `setup` (or a cache written by a kiosk that had none): every field filled. */
export function taskSetupFrom(raw: unknown): TaskSetup | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Record<string, unknown>
  const strings = (v: unknown) => (Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [])
  return {
    state: typeof r.state === 'string' ? r.state : 'ok',
    matchRule: typeof (r.match_rule ?? r.matchRule) === 'string' ? String(r.match_rule ?? r.matchRule) : '',
    listsSeen: strings(r.lists_seen ?? r.listsSeen),
    matchedLists: strings(r.matched_lists ?? r.matchedLists),
    closest: typeof r.closest === 'string' ? r.closest : null,
  }
}

// no_builtin_list: Kids-TaDa lists (ADR-0063), and none made for this child yet.
const SETUP_STATES = ['token_missing', 'token_invalid', 'api_disabled', 'unreachable', 'no_matching_list', 'no_list_today', 'no_builtin_list', 'ok'] as const
type SetupState = typeof SETUP_STATES[number]
const asSetupState = (s: string): SetupState => (SETUP_STATES as readonly string[]).includes(s) ? s as SetupState : 'unreachable'

/** The explanation itself, shared by the child's column and the checklist's step 4. */
function SetupDetail({ setup, name, dark }: { setup: TaskSetup; name: string; dark: boolean }) {
  const t = useT()
  const state = asSetupState(setup.state)
  const rule = setup.matchRule || name
  const muted = dark ? 'text-white/70' : 'text-gray-500'
  const titles = state === 'no_matching_list' ? setup.listsSeen : state === 'no_list_today' ? setup.matchedLists : []
  return (
    <div className="flex flex-col gap-1.5">
      <p>{state === 'no_matching_list' ? t('setup.no_matching_list', { rule })
        : state === 'no_list_today' ? t('setup.no_list_today', { name })
        : t(`setup.${state}`, { name })}</p>
      {state === 'no_matching_list' && <p className={muted}>{t('setup.namingRule', { rule })}</p>}
      {state === 'no_matching_list' && titles.length > 0 && <p className={muted}>{t('setup.listsSeen')}</p>}
      {titles.length > 0 && (
        <ul className="flex flex-col gap-0.5 font-mono text-sm">
          {titles.map(title => (
            <li key={title}>
              • {title}{title === setup.closest && <span className="ml-2 font-sans font-bold text-amber-500">← {t('setup.closest')}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

// Who can do what about it: make a list, connect or do without Google, or correct a list there.
const fixFor = (state: SetupState) => (
  state === 'no_builtin_list' ? 'setup.fixBuiltin' as const
    : ['token_missing', 'token_invalid', 'api_disabled', 'unreachable'].includes(state) ? 'setup.fixConnection' as const
      : 'setup.fix' as const
)

/** In a child's column, in place of the empty list (ADR-0056). */
export function EmptyColumnCard({ setup, name }: { setup: TaskSetup; name: string }) {
  const t = useT()
  return (
    <div className="rounded-2xl bg-black/45 text-white p-4 flex flex-col gap-2 text-base">
      <p className="text-lg font-bold">🔎 {t('setup.title', { name })}</p>
      <SetupDetail setup={setup} name={name} dark />
      <p className="text-sm text-white/70">{t(fixFor(asSetupState(setup.state)))}</p>
    </div>
  )
}

// ─── The checklist ────────────────────────────────────────────────────────────

type SetupStatus = {
  // 'skipped': Kids-TaDa lists are the source and no Google token is around (ADR-0063).
  demo: boolean; children: number; google: 'ok' | 'missing' | 'invalid' | 'unreachable' | 'skipped'
  // Absent from a backend older than ADR-0063, which only knew Google.
  task_source?: 'google' | 'builtin'
  per_child: ({ id: string; name: string } & Record<string, unknown>)[]
  first_task_ticked: boolean
}

function useSetupStatus(api: string) {
  const [status, setStatus] = useState<SetupStatus | null>(null)
  const [reachable, setReachable] = useState<boolean | null>(null)
  const load = useCallback(() => {
    fetch(`${api}/setup/status`)
      .then(r => { if (!r.ok) throw new Error(String(r.status)); return r.json() })
      .then((s: SetupStatus) => { setStatus(s); setReachable(true) })
      .catch(() => setReachable(false))
  }, [api])
  useEffect(() => {
    load()
    const id = setInterval(load, STATUS_REFRESH_MS)
    return () => clearInterval(id)
  }, [load])
  return { status, reachable }
}

// 'optional': nothing to do, but it can be done (Google, with Kids-TaDa lists — ADR-0063).
type StepState = 'ok' | 'todo' | 'problem' | 'optional'

function Step({ n, title, state, children }: { n: number; title: string; state: StepState; children?: ReactNode }) {
  const t = useT()
  const icon = state === 'ok' ? '✅' : state === 'problem' ? '❌' : state === 'optional' ? '➖' : '⏳'
  const label = state === 'ok' ? t('onboarding.stateOk') : state === 'problem' ? t('onboarding.stateProblem')
    : state === 'optional' ? t('onboarding.stateOptional') : t('onboarding.stateTodo')
  return (
    <li className={`flex gap-3 py-2 border-b border-gray-200 last:border-0 ${state === 'ok' || state === 'optional' ? 'opacity-70' : ''}`}>
      <span className="text-2xl leading-none" aria-hidden="true">{icon}</span>
      <div className="flex-1 flex flex-col gap-1">
        <div className="flex justify-between gap-3">
          <span className="font-bold text-lg">{n}. {title}</span>
          <span className="text-sm text-gray-400 shrink-0">{label}</span>
        </div>
        {state !== 'ok' || children ? <div className="text-base text-gray-700 flex flex-col gap-1">{children}</div> : null}
      </div>
    </li>
  )
}

const Cmd = ({ children }: { children: string }) => (
  <code className="self-start font-mono text-sm bg-gray-100 rounded-lg px-2 py-1">{children}</code>
)

function Checklist({ api, demoName }: { api: string; demoName: string | null }) {
  const t = useT()
  const { status, reachable } = useSetupStatus(api)
  const backend: StepState = reachable === false ? 'problem' : status ? 'ok' : 'todo'
  const builtin = status?.task_source === 'builtin'
  const google: StepState = !status ? 'todo' : status.google === 'ok' ? 'ok' : status.google === 'skipped' ? 'optional'
    : status.google === 'missing' ? 'todo' : 'problem'
  const hasChild = !!status && status.children > 0
  const childProblems = (status?.per_child ?? [])
    .map(c => ({ name: c.name, setup: taskSetupFrom(c) }))
    .filter((c): c is { name: string; setup: TaskSetup } => !!c.setup && c.setup.state !== 'ok')
  const lists: StepState = !hasChild ? 'todo' : childProblems.length === 0 ? 'ok' : 'problem'
  const ticked: StepState = status?.first_task_ticked ? 'ok' : 'todo'
  const exampleName = status?.per_child[0]?.name ?? 'John'

  return (
    <div className="flex gap-6 items-start">
      <ol className="flex-1 flex flex-col">
        <Step n={1} title={t('onboarding.step1.title')} state={backend}>
          {backend === 'ok' ? t('onboarding.step1.ok') : backend === 'todo' ? null : (
            <><span>{t('onboarding.step1.problem')}</span><Cmd>docker compose ps</Cmd><Cmd>docker compose logs kids-tada-backend</Cmd></>
          )}
        </Step>
        <Step n={2} title={t('onboarding.step2.title')} state={google}>
          {google === 'ok' ? t(builtin ? 'onboarding.step2.okBuiltin' : 'onboarding.step2.ok')
            : status?.google === 'skipped' ? t('onboarding.step2.skipped')
            : status ? t(`onboarding.step2.${status.google === 'ok' ? 'missing' : status.google}`) : null}
        </Step>
        <Step n={3} title={t('onboarding.step3.title')} state={hasChild ? 'ok' : 'todo'}>
          {hasChild ? t('onboarding.step3.ok', { count: status.children }) : (
            <>
              <span>{t('onboarding.step3.todo')}</span>
              {demoName && <span className="text-gray-500">{t('onboarding.step3.demo', { name: demoName })}</span>}
            </>
          )}
        </Step>
        <Step n={4} title={builtin ? t('onboarding.step4.titleBuiltin') : t('onboarding.step4.title')} state={lists}>
          {lists === 'ok' ? t('onboarding.step4.ok') : childProblems.length > 0 ? childProblems.map(c => (
            <div key={c.name} className="rounded-xl bg-amber-50 border border-amber-300 p-3">
              <p className="font-bold">{c.name}</p>
              <SetupDetail setup={c.setup} name={c.name} dark={false} />
            </div>
          )) : builtin ? t('onboarding.step4.todoBuiltin') : t('onboarding.step4.todo', { name: exampleName })}
        </Step>
        <Step n={5} title={t('onboarding.step5.title')} state={ticked}>
          {ticked === 'ok' ? <><span>{t('onboarding.step5.ok')}</span><span className="font-bold">{t('onboarding.step5.next')}</span></> : t('onboarding.step5.todo')}
        </Step>
      </ol>
      <div className="shrink-0 flex flex-col items-center gap-2 text-center text-sm text-gray-500 w-32">
        <LinkQrCode url={GUIDE_URL} size={120} />
        <span>{t('onboarding.guideQr')}</span>
      </div>
    </div>
  )
}

// ─── The three big links ──────────────────────────────────────────────────────

function Viewer({ url, onClose }: { url: string; onClose: () => void }) {
  const t = useT()
  return createPortal(
    <div className="fixed inset-0 z-[60] bg-black/80 flex flex-col p-3 gap-2">
      <button onClick={onClose} className="self-end text-lg font-bold px-4 py-2 rounded-full bg-white text-gray-800 active:scale-95">
        ✕ {t('onboarding.viewerClose')}
      </button>
      <iframe src={url} title={url} className="flex-1 w-full rounded-2xl bg-white" />
    </div>,
    document.body,
  )
}

function LinkTile({ icon, title, text, url, openHere }: {
  icon: string; title: string; text: string; url: string; openHere: boolean
}) {
  const t = useT()
  const [open, setOpen] = useState(false)
  // The doc-as-code pages open in the kiosk; GitHub refuses to be framed, so it is a QR only.
  const body = (
    <>
      <div className="flex-1 flex flex-col items-start gap-1 text-left">
        <span className="text-4xl" aria-hidden="true">{icon}</span>
        <span className="text-xl font-extrabold leading-tight">{title}</span>
        <span className="text-sm text-gray-500">{text}</span>
        <span className="text-xs text-gray-400 mt-1">{openHere ? t('onboarding.tapToOpen') : t('onboarding.scanToOpen')}</span>
      </div>
      <LinkQrCode url={url} size={104} />
    </>
  )
  const box = 'flex-1 min-w-[18rem] flex items-center gap-3 rounded-3xl border-2 border-gray-200 bg-white p-4'
  return openHere ? (
    <>
      <button onClick={() => setOpen(true)} className={`${box} hover:border-blue-400 active:scale-[0.98] transition-all`}>{body}</button>
      {open && <Viewer url={url} onClose={() => setOpen(false)} />}
    </>
  ) : <div className={box}>{body}</div>
}

/** Welcome, the three links, and the live checklist. The whole Welcome screen while no child
 *  is configured; the "Getting started" tab of ❓ Help afterwards. */
export function GettingStarted({ api, demoName }: { api: string; demoName: string | null }) {
  const t = useT()
  return (
    <div className="flex flex-col gap-4 text-gray-800">
      <div className="text-center flex flex-col gap-1">
        <h1 className="text-4xl font-extrabold">{t('onboarding.welcome')}</h1>
        <p className="text-lg text-gray-600 max-w-3xl mx-auto">{t('onboarding.intro')}</p>
      </div>
      <div className="flex flex-wrap gap-4">
        <LinkTile icon="📐" title={t('onboarding.specTitle')} text={t('onboarding.specText')} url={docPageUrl('doc-as-code-specifications')} openHere />
        <LinkTile icon="🏗️" title={t('onboarding.docTitle')} text={t('onboarding.docText')} url={docPageUrl('doc-as-code-architecture')} openHere />
        <LinkTile icon="🗄️" title={t('onboarding.dbTitle')} text={t('onboarding.dbText')} url={docPageUrl('doc-as-code-database')} openHere />
        <LinkTile icon="🐙" title={t('onboarding.githubTitle')} text={t('onboarding.githubText')} url={CONTRIBUTING_URL} openHere={false} />
      </div>
      <div className="rounded-3xl bg-white border-2 border-gray-200 px-5 py-4">
        <h2 className="text-2xl font-extrabold mb-1">{t('onboarding.nextSteps')}</h2>
        <Checklist api={api} demoName={demoName} />
      </div>
    </div>
  )
}

export function WelcomeScreen({ api, demoName }: { api: string; demoName: string | null }) {
  return (
    <div className="flex-1 min-h-0 overflow-y-auto bg-gray-50 p-5">
      <div className="max-w-6xl mx-auto"><GettingStarted api={api} demoName={demoName} /></div>
    </div>
  )
}

// ─── ❓ Help, and the pointer to it ────────────────────────────────────────────

// The same size as the top bar's other buttons (⚙️, 🔄, 🌙); only its blue sets it apart.
export function HelpButton({ onOpen }: { onOpen: () => void }) {
  const t = useT()
  return (
    <button
      onClick={onOpen}
      className="shrink-0 text-sm font-normal px-3 py-1 rounded-full bg-blue-600 hover:bg-blue-500 active:scale-95 transition-all"
      title={t('help.button')} aria-label={t('help.button')}
    >
      ❓ {t('help.button')}
    </button>
  )
}

export type HelpTab = 'modules' | 'start' | 'faq' | 'ask'

export function HelpOverlay({ api, demoName, firstTab, onClose }: {
  api: string; demoName: string | null; firstTab: HelpTab; onClose: () => void
}) {
  const t = useT()
  const [tab, setTab] = useState<HelpTab>(firstTab)
  const [page, setPage] = useState<FaqPage | null>(null)
  const tabClass = (active: boolean) =>
    `px-4 py-2 font-bold border-b-4 ${active ? 'text-blue-600 border-blue-500' : 'text-gray-500 border-transparent'}`
  return createPortal(
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-gray-50 rounded-3xl shadow-2xl w-full max-w-6xl max-h-[94vh] overflow-y-auto p-6 flex flex-col gap-4" onClick={e => e.stopPropagation()}>
        <div className="flex justify-between items-center text-gray-800">
          <h2 className="text-2xl font-bold">❓ {t('help.title')}</h2>
          <button onClick={onClose} className="text-2xl leading-none px-2 text-gray-400 hover:text-gray-700" aria-label={t('help.close')}>✕</button>
        </div>
        {/* ADR-0050's Documentation tab joins these later. */}
        <div className="flex gap-2 border-b border-gray-200">
          {(['modules', 'start', 'faq', 'ask'] as const).map(id => (
            <button key={id} onClick={() => setTab(id)} aria-pressed={tab === id} className={tabClass(tab === id)}>{t(`help.tab.${id}`)}</button>
          ))}
        </div>
        {tab === 'modules' && <HelpModules api={api} />}
        {tab === 'start' && <GettingStarted api={api} demoName={demoName} />}
        {tab === 'faq' && <Faq onOpenPage={setPage} />}
        {tab === 'ask' && <HelpAsk />}
        {page && <Viewer url={docPageUrl(`doc-as-code-${page}`)} onClose={() => setPage(null)} />}
      </div>
    </div>,
    document.body,
  )
}

export function useHelpPointer() {
  const [seen, setSeen] = useState(() => localStorage.getItem(HELP_POINTER_KEY) === 'true')
  const dismiss = useCallback(() => {
    localStorage.setItem(HELP_POINTER_KEY, 'true')
    setSeen(true)
  }, [])
  return { seen, dismiss }
}

/** Once, after the first real child appears: where help lives from now on. */
export function HelpPointer({ onDismiss }: { onDismiss: () => void }) {
  const t = useT()
  return (
    <div className="flex justify-end px-4 py-2 bg-blue-600 text-white">
      <div className="flex items-center gap-3 text-lg font-bold">
        <button onClick={onDismiss} className="text-sm font-normal px-3 py-1 rounded-full bg-white/20 hover:bg-white/30">
          {t('help.pointerDismiss')}
        </button>
        <span>{t('help.pointer')}</span>
        <span className="text-4xl leading-none animate-bounce mr-6" aria-hidden="true">⬆</span>
      </div>
    </div>
  )
}

export function DemoBanner({ name, onNext }: { name: string; onNext: () => void }) {
  const t = useT()
  return (
    <div className="flex flex-wrap items-center justify-center gap-3 px-4 py-2 bg-amber-400 text-amber-950 text-lg font-bold">
      <span>🧪 {t('onboarding.demoBanner', { name })}</span>
      <button onClick={onNext} className="text-base px-4 py-1 rounded-full bg-amber-950 text-amber-100 active:scale-95">
        {t('onboarding.demoNext')} →
      </button>
    </div>
  )
}
