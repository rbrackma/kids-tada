import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react'
import type { ChildSummary } from '../shared'
import { Chevron, ChildPicker, Section, StatusLine } from '../ui'
import { useT } from '../i18n'
import { SecretHelp } from '../SecretHelp'
import { ChildAccounts, LinkGuide, SERVICES, fetchLinks, useLinksChanged, type LinkProvider, type Links } from './child_links'
import { ManagedBy, ManagedChip, type SystemControl } from './managed_by'
import { addressPart, setAddressPart } from './screens'

// Family Link, Family Safety and Steam, all built the same way (ADR-0082): the parent account that
// manages the family there, then every child under it. A child without an account has a button like the
// others, and behind it the steps to link them.

const PARENT = 'accounts' // `#family/screen/steam/accounts` opens the parent account
const child = (children: ChildSummary[], id: string | undefined) => children.find(c => c.id === id)?.id

// The same child on every system's page, also when going from one to the other.
let lastChild = ''

export function SystemPage({ provider, icon, help, control, children, linkedIds, state, connected, problem, account, signIn, secret, extra, reload, render }: {
  provider: LinkProvider; icon: string; help: string; control: SystemControl; children: ChildSummary[]
  linkedIds: string[]
  state: 'loading' | 'down' | 'ready'
  connected: boolean
  problem: string // what is wrong, when it isn't connected
  account?: string | null // whose sign-in it is, where the service says so
  signIn: ReactNode; secret: Parameters<typeof SecretHelp>[0]['what']; extra?: ReactNode
  reload: () => void
  render: (child: ChildSummary) => ReactNode // a linked child's limits; null when they can't be shown
}) {
  const t = useT()
  const service = SERVICES[provider].name
  const [, moved] = useState(0)
  useEffect(() => {
    const read = () => moved(n => n + 1)
    window.addEventListener('hashchange', read)
    window.addEventListener('popstate', read)
    return () => { window.removeEventListener('hashchange', read); window.removeEventListener('popstate', read) }
  }, [])
  lastChild = child(children, addressPart(3)) ?? lastChild
  const who = child(children, lastChild) ?? (children.find(c => linkedIds.includes(c.id)) ?? children[0])?.id
  const linked = children.filter(c => linkedIds.includes(c.id))
  const chosen = children.find(c => c.id === who)

  // The accounts of the family: read only when somebody has to be linked, or the parent account is open.
  const [accountOpen, setAccountOpen] = useState(false)
  const wanted = connected && (accountOpen || (!!chosen && !linked.includes(chosen)))
  const [links, setLinks] = useState<Links | null>(null)
  const load = useCallback(() => { fetchLinks(provider).then(setLinks).catch(() => setLinks({ links: {}, accounts: null })) }, [provider])
  useEffect(() => { if (wanted) load() }, [wanted, load])
  const changed = useCallback(() => { if (wanted) load(); reload() }, [wanted, load, reload])
  useLinksChanged(changed)

  const summary = state === 'loading' ? t('common.loading')
    : !connected ? <span className="text-amber-300">⚠️ {problem}</span>
      : <span className="text-green-300">✓ {t('system.connected')}{account ? ` (${account})` : ''}{linked.length > 0 && ` · ${t('system.manages', { names: linked.map(c => c.name).join(', ') })}`}</span>

  return (
    <Section icon={icon} title={<>{service}<ManagedChip control={control} /></>} help={help}>
      <ParentAccount summary={summary} attention={state !== 'loading' && (!connected || control.managed === false)} onOpen={setAccountOpen}>
        <StatusLine>{signIn}</StatusLine>
        <div className="mb-3"><SecretHelp what={secret} /></div>
        {connected && links && <ChildAccounts provider={provider} children={children} data={links} onRetry={load} />}
        {/* A question for later: first the sign-in. */}
        {(connected || control.managed === false) && <ManagedBy control={control} />}
        {extra}
      </ParentAccount>

      {state === 'ready' && chosen && (
        <>
          <div className="mb-3">
            <ChildPicker
              children={children.map(c => ({ ...c, note: linked.includes(c) ? undefined : t('children.account.unlinked') }))} value={chosen.id}
              onChange={id => { lastChild = id; setAddressPart(3, id); moved(n => n + 1) }}
            />
          </div>
          {/* The others stay loaded, only hidden, with a change not saved yet. */}
          {linked.map(c => {
            const limits = control.managed === false ? null : render(c)
            return (
              <div key={c.id} className={c.id === chosen.id ? '' : 'hidden'}>
                {limits ?? (
                  <div className="card mb-3 text-sm">
                    <h3 className="text-base font-bold" style={{ color: c.color }}>{c.name}</h3>
                    <p>{control.managed === false ? t('system.elsewhere', { service }) : t('system.connectFirst')}</p>
                  </div>
                )}
              </div>
            )
          })}
          {!linked.includes(chosen) && (
            <LinkGuide key={chosen.id} provider={provider} child={chosen} siblings={children} connected={connected} data={links} onRetry={load} />
          )}
        </>
      )}
    </Section>
  )
}

// The parent account: always the first thing on the page, one line while all is well. It opens by
// itself when the sign-in is missing or Kids-TaDa isn't in charge.
function ParentAccount({ summary, attention, onOpen, children }: {
  summary: ReactNode; attention: boolean; onOpen: (open: boolean) => void; children: ReactNode
}) {
  const t = useT()
  const [choice, setChoice] = useState<boolean | null>(null)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const read = () => {
      if (addressPart(3) !== PARENT || !box.current?.offsetParent) return
      setChoice(true)
      box.current.scrollIntoView({ block: 'start' })
    }
    // After the page has shown it: hidden, it can't be brought into view.
    const later = () => { window.setTimeout(read, 150) }
    later()
    window.addEventListener('hashchange', later)
    return () => window.removeEventListener('hashchange', later)
  }, [])
  const open = choice ?? attention
  useEffect(() => { onOpen(open) }, [open, onOpen])
  return (
    <div ref={box} className="scroll-mt-20 mb-4 rounded-2xl bg-white/[0.07] ring-1 ring-white/15 px-3 py-1">
      <button type="button" onClick={() => setChoice(!open)} aria-expanded={open} className="w-full min-h-[3rem] flex items-center gap-2.5 text-left text-white">
        <Chevron open={open} />
        <span className="flex-1 min-w-0">
          <span className="block font-bold"><span aria-hidden="true">👤</span> {t('system.parent')}</span>
          <span className="block text-sm">{summary}</span>
        </span>
      </button>
      {/* Used: it stays open, even once nothing is missing any more. */}
      {open && <div className="pt-1 pb-3" onClickCapture={() => setChoice(true)}>{children}</div>}
    </div>
  )
}
