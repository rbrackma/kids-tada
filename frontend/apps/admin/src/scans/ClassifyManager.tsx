import { useCallback, useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { Check, Field, FoldedList, Note, Rich, Section } from '../ui'
import { useT, type T } from '../i18n'
import { fr } from '../i18n/fr'
import { ask, tell } from '../dialog'

// Classement des scans (ADR-0034).
//
// The classify container proposes a child and a subject for each scanned document, and a
// child accepts or corrects that on the kiosk (ADR-0033). This is where a parent shapes
// *how* it decides — the nicknames it recognises and the words it looks for — and sees
// what it did with recent scans and why, so a change can be judged by its effect.
//
// Like the homework module's section this calls the module directly rather than through
// the backend: the rules are the module's own, not part of any shared contract.

const CLASSIFY_API = `${window.location.protocol}//${window.location.hostname}:8002`

type Word = { word: string; source: 'builtin' | 'custom'; removed: boolean }

type SubjectRules = {
  name: string; builtin: boolean; customised: boolean; language: string | null
  strong: Word[]; keywords: Word[]
}

type ChildRules = { id: string; name: string; aliases: string[]; forced: boolean }

type Rules = { children: ChildRules[]; subjects: SubjectRules[]; customised: boolean; languages: string[] }

// What is sent back: the household's edits only, never the built-in words themselves.
type Overrides = {
  children: { id: string; names: string[]; forced?: boolean }[]
  subjects: Record<string, { strong: string[]; keywords: string[]; remove: string[]; language?: string }>
}

type Reclassified = { checked: number; changed: number }

type ScanDoc = {
  id: string; filename: string; scannedAt: string; state: string; status: string
  childId: string | null; subject: string | null; confidence: number; alternatives: string[]
  docType: string | null; reasons: string[]
  filedSubject: string | null; filedPath: string | null
  trashedAt: string | null; purgeAt: string | null
}

type ChildColor = { id: string; color: string }

type WordKind = 'strong' | 'keywords'

// ─── talking to the module ──────────────────────────────────────────────────────────

function toOverrides(rules: Rules): Overrides {
  const subjects: Overrides['subjects'] = {}
  for (const s of rules.subjects) {
    const strong = s.strong.filter(w => w.source === 'custom' && !w.removed).map(w => w.word)
    const keywords = s.keywords.filter(w => w.source === 'custom' && !w.removed).map(w => w.word)
    const remove = [...s.strong, ...s.keywords]
      .filter(w => w.source === 'builtin' && w.removed).map(w => w.word)
    // A built-in subject's language is already the built-in one; only a subject the
    // household made needs to say it, or every language subject would look "edited".
    const language = !s.builtin && s.language ? s.language : undefined
    if (!strong.length && !keywords.length && !remove.length && !language) continue
    subjects[s.name] = { strong, keywords, remove, ...(language ? { language } : {}) }
  }
  return {
    children: rules.children
      .filter(c => c.aliases.length || c.forced)
      .map(c => ({ id: c.id, names: c.aliases, ...(c.forced ? { forced: true } : {}) })),
    subjects,
  }
}

async function fetchRules(): Promise<Rules> {
  const res = await fetch(`${CLASSIFY_API}/admin/rules`)
  if (!res.ok) throw new Error(`rules ${res.status}`)
  return res.json()
}

async function fetchDocuments(): Promise<ScanDoc[]> {
  const res = await fetch(`${CLASSIFY_API}/admin/documents?limit=30`)
  if (!res.ok) throw new Error(`documents ${res.status}`)
  return (await res.json()).map((d: Record<string, never>) => ({
    id: d['id'], filename: d['filename'], scannedAt: d['scanned_at'], state: d['state'],
    status: d['status'], childId: d['child_id'], subject: d['subject'],
    confidence: d['confidence'], alternatives: d['alternatives'], docType: d['doc_type'],
    reasons: d['reasons'], filedSubject: d['filed_subject'], filedPath: d['filed_path'],
    trashedAt: d['trashed_at'], purgeAt: d['purge_at'],
  }))
}

type SaveResult = { ok: true; rules: Rules; reclassified: Reclassified } | { ok: false; error: string }

async function sendRules(t: T, method: 'PUT' | 'DELETE', body?: Overrides): Promise<SaveResult> {
  try {
    const res = await fetch(`${CLASSIFY_API}/admin/rules`, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    })
    if (!res.ok) {
      // A 422 carries the reason in plain words ("subject name 'Autre' is reserved…").
      let detail = t('scans.errorCode', { code: res.status })
      try {
        const data = await res.json()
        if (typeof data.detail === 'string') detail = data.detail
        else if (Array.isArray(data.detail)) detail = t('scans.invalidValue')
      } catch { /* keep the status text */ }
      return { ok: false, error: detail }
    }
    const data = await res.json()
    return { ok: true, rules: data.rules, reclassified: data.reclassified }
  } catch {
    return { ok: false, error: t('scans.unreachable') }
  }
}

async function assignChild(
  t: T, docId: string, childId: string | null,
): Promise<{ ok: true } | { ok: false; error: string }> {
  try {
    const res = await fetch(`${CLASSIFY_API}/admin/documents/${docId}/child`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ child_id: childId }),
    })
    if (!res.ok) return { ok: false, error: t('scans.errorCode', { code: res.status }) }
    return { ok: true }
  } catch {
    return { ok: false, error: t('scans.unreachable') }
  }
}

// ─── deleting scans (ADR-0040) ──────────────────────────────────────────────────────

type DocumentActionResult = { ok: true } | { ok: false; error: string }

// Delete goes to a trash and restore takes it back: nothing here erases a file.
async function postDocumentAction(
  t: T, docId: string, action: 'trash' | 'restore'
): Promise<DocumentActionResult> {
  try {
    const res = await fetch(`${CLASSIFY_API}/admin/documents/${docId}/${action}`, { method: 'POST' })
    if (!res.ok) {
      let detail = t('scans.errorCode', { code: res.status })
      try {
        const data = await res.json()
        if (typeof data.detail === 'string') detail = data.detail
      } catch { /* keep the status text */ }
      return { ok: false, error: detail }
    }
    return { ok: true }
  } catch {
    return { ok: false, error: t('scans.unreachable') }
  }
}

// ─── course folders (ADR-0039) ──────────────────────────────────────────────────────

type CourseSubject = { name: string; suggested: string[]; override: string[] | null; effective: string[] }
type CourseChild = { id: string; name: string; folders: string[]; subjects: CourseSubject[] }
type Courses = { enabled: boolean; ignore: string[]; children: CourseChild[] }
type CourseEdits = Record<string, Record<string, string[]>>
type CourseSave = { ok: true; courses: Courses; reclassified: Reclassified } | { ok: false; error: string }

async function fetchCourses(): Promise<Courses> {
  const res = await fetch(`${CLASSIFY_API}/admin/courses`)
  if (!res.ok) throw new Error(`courses ${res.status}`)
  return res.json()
}

async function sendCourses(t: T, method: 'PUT' | 'DELETE', children?: CourseEdits): Promise<CourseSave> {
  try {
    const res = await fetch(`${CLASSIFY_API}/admin/courses`, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: children ? JSON.stringify({ children }) : undefined,
    })
    if (!res.ok) {
      let detail = t('scans.errorCode', { code: res.status })
      try {
        const data = await res.json()
        if (typeof data.detail === 'string') detail = data.detail
      } catch { /* keep the status text */ }
      return { ok: false, error: detail }
    }
    const data = await res.json()
    return { ok: true, courses: data.courses, reclassified: data.reclassified }
  } catch {
    return { ok: false, error: t('scans.unreachable') }
  }
}

// Only the choices that differ from the suggestion are stored, so a new school year's
// folders are suggested afresh instead of being pinned to last year's names.
function courseEdits(courses: Courses): CourseEdits {
  const out: CourseEdits = {}
  for (const child of courses.children) {
    const own: Record<string, string[]> = {}
    for (const s of child.subjects) if (s.override) own[s.name] = s.override
    if (Object.keys(own).length) out[child.id] = own
  }
  return out
}

function toggleFolder(courses: Courses, childId: string, subject: string, folder: string): CourseEdits {
  const edits = courseEdits(courses)
  const child = courses.children.find(c => c.id === childId)
  const current = child?.subjects.find(s => s.name === subject)
  if (!child || !current) return edits
  const next = current.effective.includes(folder)
    ? current.effective.filter(f => f !== folder)
    : [...current.effective, folder]
  const sameAsSuggestion =
    next.length === current.suggested.length && next.every(f => current.suggested.includes(f))
  const own = { ...(edits[childId] ?? {}) }
  if (sameAsSuggestion) delete own[subject]
  else own[subject] = next
  const out = { ...edits }
  if (Object.keys(own).length) out[childId] = own
  else delete out[childId]
  return out
}

type SchemaStatus = {
  upToDate: boolean
  pending: { table: string; column: string; definition: string }[]
  blocked: { table: string; column: string; reason: string }[]
}

async function fetchSchemaStatus(): Promise<SchemaStatus> {
  const res = await fetch(`${CLASSIFY_API}/admin/schema`)
  if (!res.ok) throw new Error(`schema ${res.status}`)
  const d = await res.json()
  return { upToDate: d.up_to_date, pending: d.pending, blocked: d.blocked }
}

// ─── pure edits: each returns the new rules, leaving the input untouched ────────────

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase()

function withSubject(rules: Rules, name: string, edit: (s: SubjectRules) => SubjectRules): Rules {
  return { ...rules, subjects: rules.subjects.map(s => (s.name === name ? edit(s) : s)) }
}

function addWord(rules: Rules, subject: string, kind: WordKind, raw: string): Rules {
  const word = raw.trim()
  if (!word) return rules
  return withSubject(rules, subject, s => {
    const existing = [...s.strong, ...s.keywords].find(w => same(w.word, word))
    if (existing && !existing.removed) return s // already there, in either list
    if (existing) {
      // A built-in word that had been taken out: adding it again means bringing it back.
      const restore = (w: Word) => (w === existing ? { ...w, removed: false } : w)
      return { ...s, strong: s.strong.map(restore), keywords: s.keywords.map(restore) }
    }
    return { ...s, [kind]: [...s[kind], { word, source: 'custom', removed: false }] }
  })
}

function removeWord(rules: Rules, subject: string, kind: WordKind, word: string): Rules {
  return withSubject(rules, subject, s => ({
    ...s,
    [kind]: s[kind].flatMap(w => {
      if (w.word !== word) return [w]
      // A built-in word is struck through, so it can be restored; one the household
      // added is simply deleted.
      return w.source === 'builtin' ? [{ ...w, removed: true }] : []
    }),
  }))
}

function restoreWord(rules: Rules, subject: string, kind: WordKind, word: string): Rules {
  return withSubject(rules, subject, s => ({
    ...s,
    [kind]: s[kind].map(w => (w.word === word ? { ...w, removed: false } : w)),
  }))
}

function resetSubject(rules: Rules, subject: string): Rules {
  const target = rules.subjects.find(s => s.name === subject)
  if (target && !target.builtin) {
    return { ...rules, subjects: rules.subjects.filter(s => s.name !== subject) }
  }
  return withSubject(rules, subject, s => ({
    ...s,
    customised: false,
    strong: s.strong.filter(w => w.source === 'builtin').map(w => ({ ...w, removed: false })),
    keywords: s.keywords.filter(w => w.source === 'builtin').map(w => ({ ...w, removed: false })),
  }))
}

function addSubject(rules: Rules, name: string, firstWord: string): Rules {
  return {
    ...rules,
    subjects: [
      ...rules.subjects,
      {
        name: name.trim(), builtin: false, customised: true, language: null,
        strong: [{ word: firstWord.trim(), source: 'custom', removed: false }], keywords: [],
      },
    ],
  }
}

function addAlias(rules: Rules, childId: string, raw: string): Rules {
  const alias = raw.trim()
  return {
    ...rules,
    children: rules.children.map(c =>
      c.id !== childId || !alias || c.aliases.some(a => same(a, alias)) ? c : { ...c, aliases: [...c.aliases, alias] }),
  }
}

function removeAlias(rules: Rules, childId: string, alias: string): Rules {
  return {
    ...rules,
    children: rules.children.map(c =>
      c.id !== childId ? c : { ...c, aliases: c.aliases.filter(a => a !== alias) }),
  }
}

// Setting it for one child clears it for every other: only one hard rule at a time.
function setForced(rules: Rules, childId: string, forced: boolean): Rules {
  return {
    ...rules,
    children: rules.children.map(c => {
      if (c.id === childId) return { ...c, forced }
      return forced ? { ...c, forced: false } : c
    }),
  }
}

// ─── small pieces ───────────────────────────────────────────────────────────────────

function formatWhen(iso: string, locale: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return d.toLocaleString(locale, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

const STATUS_CLASS: Record<keyof typeof fr.scans.docs.status, string> = {
  ready: 'bg-green-100 text-green-700',
  needs_child: 'bg-amber-100 text-amber-700',
  needs_subject: 'bg-amber-100 text-amber-700',
  needs_review: 'bg-red-100 text-red-700',
  no_text: 'bg-gray-100 text-gray-600',
}

const isOneOf = <O extends object>(options: O, key: string): key is keyof O & string => key in options

function statusLabel(status: string, t: T): { text: string; className: string } {
  return isOneOf(STATUS_CLASS, status)
    ? { text: t(`scans.docs.status.${status}`), className: STATUS_CLASS[status] }
    : { text: status, className: 'bg-gray-100 text-gray-600' }
}

function stateLabel(state: string, t: T): string {
  return isOneOf(fr.scans.docs.state, state) ? t(`scans.docs.state.${state}`) : state
}

// The module stores a document's type and its reasons as text, French and English mixed
// (modules/classify/app/taxonomy.py and classifier.py). The words it matched stay as they are in
// the document; the phrases around them are translated here.
const DOC_TYPE: Record<string, keyof typeof fr.scans.docs.type> = {
  'Corrigé': 'correction', 'Contrôle': 'test', 'Leçon': 'lesson', 'Exercices': 'exercises', // i18n-ok: stored values
}

function docTypeLabel(type: string, t: T): string {
  return DOC_TYPE[type] ? t(`scans.docs.type.${DOC_TYPE[type]}`) : type
}

function languageName(code: string, locale: string): string {
  // Missing on older browsers: the code itself then.
  return typeof Intl.DisplayNames === 'function' ? new Intl.DisplayNames(locale, { type: 'language' }).of(code) ?? code : code
}

function reasonText(reason: string, t: T, locale: string, children: ChildRules[]): string {
  const withNames = (ids: string) => children.reduce((text, c) => text.replace(new RegExp(`\\b${c.id}\\b`), c.name), ids)
  return reason
    .replace(/\(en-tête\)/g, t('scans.docs.reason.header')) // i18n-ok: stored value
    .replace(/\(reversed\)/g, t('scans.docs.reason.reversed'))
    .replace('règle : toujours assigné à cet enfant', t('scans.docs.reason.forced')) // i18n-ok: stored value
    .replace(/text mostly in (\w+)/, (_, code: string) => t('scans.docs.reason.language', { language: languageName(code, locale) }))
    .replace(/^child ambiguous: (.+)$/, (_, ids: string) => `${t('scans.docs.reason.ambiguous')}: ${withNames(ids)}`)
    .replace(/^child ([^:]+)/, (_, id: string) => t('scans.docs.reason.child', { name: withNames(id) }))
}

function AddInput({ placeholder, buttonLabel, onAdd, disabled }: {
  placeholder: string; buttonLabel: string; disabled: boolean; onAdd: (value: string) => void
}) {
  const [value, setValue] = useState('')
  const submit = () => {
    if (!value.trim()) return
    onAdd(value)
    setValue('')
  }
  return (
    <div className="flex flex-col min-[480px]:flex-row gap-2 mt-2">
      <input
        type="text" className="field flex-1" placeholder={placeholder} aria-label={placeholder}
        value={value} disabled={disabled}
        onChange={e => setValue(e.target.value)} onKeyDown={e => e.key === 'Enter' && submit()}
      />
      <button disabled={disabled || !value.trim()} onClick={submit} className="btn btn-main shrink-0">{buttonLabel}</button>
    </div>
  )
}

// One word, a whole button: the ✕ alone is too small for a finger.
function Chip({ word, onRemove, onRestore, disabled }: {
  word: Word; disabled: boolean; onRemove: () => void; onRestore: () => void
}) {
  const t = useT()
  if (word.removed) {
    return (
      <button disabled={disabled} onClick={onRestore} title={t('scans.words.restore')} className="rounded-xl px-3 text-sm bg-gray-100 text-gray-600 line-through">
        {word.word} ↺
      </button>
    )
  }
  return (
    <button
      disabled={disabled} onClick={onRemove} title={word.source === 'custom' ? t('scans.words.deleteWord') : t('scans.words.removeWord')}
      className={`rounded-xl px-3 text-sm ${word.source === 'custom' ? 'bg-indigo-100 text-indigo-900' : 'bg-gray-200 text-gray-800'}`}
    >
      {word.word} <span aria-hidden="true" className="ml-1 font-bold">×</span>
    </button>
  )
}

// ─── the sections ───────────────────────────────────────────────────────────────────

function ChildrenNames({ rules, colors, busy, onAdd, onRemove, onForce }: {
  rules: Rules; colors: Record<string, string>; busy: boolean
  onAdd: (childId: string, alias: string) => void; onRemove: (childId: string, alias: string) => void
  onForce: (childId: string, forced: boolean) => void
}) {
  const t = useT()
  const hasForced = rules.children.some(c => c.forced)
  return (
    <Section icon="🧒" title={t('scans.names.title')} help={t('scans.names.help')}>
      {rules.children.length === 0 && <p className="text-sm text-white/85">{t('scans.names.noChild')}</p>}
      <div className="flex flex-col gap-2">
        {rules.children.map(child => (
          <div key={child.id} className="card">
            <h3 className="mb-2 text-base font-bold" style={{ color: colors[child.id] }}>{child.name}</h3>
            <div className="flex flex-wrap gap-2">
              {child.aliases.map(alias => (
                <button
                  key={alias} disabled={busy} onClick={() => onRemove(child.id, alias)} title={t('scans.names.delete')}
                  className="rounded-xl px-3 text-sm bg-indigo-100 text-indigo-900"
                >
                  {alias} <span aria-hidden="true" className="ml-1 font-bold">×</span>
                </button>
              ))}
              {child.aliases.length === 0 && <span className="text-sm text-gray-600">{t('scans.names.none')}</span>}
            </div>
            <AddInput
              placeholder={t('scans.names.placeholder', { name: child.name })}
              buttonLabel={t('common.add')} disabled={busy} onAdd={value => onAdd(child.id, value)}
            />
            <div className="mt-2">
              <Check checked={child.forced} disabled={busy || (hasForced && !child.forced)} onChange={on => onForce(child.id, on)}>
                {t('scans.names.forced', { name: child.name })}
                {hasForced && !child.forced && ` ${t('scans.names.forcedElsewhere')}`}
              </Check>
            </div>
          </div>
        ))}
      </div>
    </Section>
  )
}

function WordGroup({ title, hint, kind, subject, busy, onAdd, onRemove, onRestore }: {
  title: string; hint: string; kind: WordKind; subject: SubjectRules; busy: boolean
  onAdd: (kind: WordKind, word: string) => void
  onRemove: (kind: WordKind, word: string) => void
  onRestore: (kind: WordKind, word: string) => void
}) {
  const t = useT()
  return (
    <div className="mb-5">
      <h3 className="text-sm font-bold">{title}</h3>
      <p className="text-xs text-gray-600 mb-2">{hint}</p>
      <div className="flex flex-wrap gap-2">
        {subject[kind].map(w => (
          <Chip
            key={w.word}
            word={w}
            disabled={busy}
            onRemove={() => onRemove(kind, w.word)}
            onRestore={() => onRestore(kind, w.word)}
          />
        ))}
        {subject[kind].length === 0 && <span className="text-xs text-gray-400">{t('scans.none')}</span>}
      </div>
      <AddInput placeholder={t('scans.words.addPlaceholder')} buttonLabel={t('common.add')} disabled={busy} onAdd={word => onAdd(kind, word)} />
    </div>
  )
}

function SubjectWords({ rules, busy, onEdit, onCreate, onReset }: {
  rules: Rules; busy: boolean
  onEdit: (next: Rules) => void
  onCreate: (name: string, firstWord: string) => void
  onReset: (subject: string) => void
}) {
  const t = useT()
  const [selected, setSelected] = useState<string>(rules.subjects[0]?.name ?? '')
  const [newName, setNewName] = useState('')
  const [newWord, setNewWord] = useState('')

  // A reset can delete the subject being looked at.
  const subject = rules.subjects.find(s => s.name === selected) ?? rules.subjects[0]
  if (!subject) return null

  return (
    <Section
      icon="🔤" title={t('scans.words.title')}
      help={(
        <Rich
          text={t('scans.words.help')}
          nodes={{ strong: <b>{t('scans.words.strongWord')}</b>, keyword: <b>{t('scans.words.keyword')}</b> }}
        />
      )}
    >
      <div className="card">
      <div className="flex flex-col gap-2 mb-4">
        <select className="field font-semibold" value={subject.name} aria-label={t('scans.words.title')} onChange={e => setSelected(e.target.value)}>
          {rules.subjects.map(s => (
            <option key={s.name} value={s.name}>
              {s.name}{s.customised ? ' ✎' : ''}{s.builtin ? '' : ` ${t('scans.words.yours')}`}
            </option>
          ))}
        </select>
        {(subject.customised || !subject.builtin) && (
          <button
            disabled={busy} onClick={() => onReset(subject.name)} className="btn btn-soft"
            title={subject.builtin ? t('scans.words.resetHelp') : t('scans.words.deleteHelp')}
          >
            {subject.builtin ? `↺ ${t('scans.words.reset')}` : `🗑 ${t('common.delete')}`}
          </button>
        )}
      </div>

      <WordGroup
        title={t('scans.words.strong')} hint={t('scans.words.strongHint')} kind="strong" subject={subject} busy={busy}
        onAdd={(kind, word) => onEdit(addWord(rules, subject.name, kind, word))}
        onRemove={(kind, word) => onEdit(removeWord(rules, subject.name, kind, word))}
        onRestore={(kind, word) => onEdit(restoreWord(rules, subject.name, kind, word))}
      />
      <WordGroup
        title={t('scans.words.keywords')} hint={t('scans.words.keywordsHint')} kind="keywords" subject={subject} busy={busy}
        onAdd={(kind, word) => onEdit(addWord(rules, subject.name, kind, word))}
        onRemove={(kind, word) => onEdit(removeWord(rules, subject.name, kind, word))}
        onRestore={(kind, word) => onEdit(restoreWord(rules, subject.name, kind, word))}
      />

      <div className="border-t border-gray-200 pt-4 flex flex-col gap-2">
        <h3 className="text-sm font-bold">{t('scans.words.newTitle')}</h3>
        <p className="text-xs text-gray-600">{t('scans.words.newHelp')}</p>
        <Field label={t('scans.words.newName')}>
          <input type="text" className="field" value={newName} disabled={busy} onChange={e => setNewName(e.target.value)} />
        </Field>
        <Field label={t('scans.words.newWord')}>
          <input type="text" className="field" value={newWord} disabled={busy} onChange={e => setNewWord(e.target.value)} />
        </Field>
        <button
          disabled={busy || !newName.trim() || !newWord.trim()} className="btn btn-main"
          onClick={() => { onCreate(newName, newWord); setNewName(''); setNewWord(''); setSelected(newName.trim()) }}
        >
          + {t('scans.words.create')}
        </button>
      </div>
      </div>
    </Section>
  )
}

function RecentDocuments({
  docs, rules, colors, busy, onReclassify, onRefresh, onAssign, onTrash, onRestore,
}: {
  docs: ScanDoc[]; rules: Rules; colors: Record<string, string>; busy: boolean
  onReclassify: () => void; onRefresh: () => void
  onAssign: (docId: string, childId: string | null) => void
  onTrash: (docId: string) => void; onRestore: (docId: string) => void
}) {
  const t = useT()
  const locale = useLocale()
  const nameOf = (id: string | null) => rules.children.find(c => c.id === id)?.name ?? id
  const pending = docs.filter(d => d.state === 'pending').length

  return (
    <Section icon="🖨️" title={t('scans.docs.title')} help={t('scans.docs.help')}>
      <div className="grid grid-cols-1 min-[420px]:grid-cols-2 gap-2 mb-3">
        <button disabled={busy || pending === 0} onClick={onReclassify} title={t('scans.docs.reclassifyHelp')} className="btn btn-glass">
          🔄 {t('scans.docs.reclassify', { count: pending })}
        </button>
        <button disabled={busy} onClick={onRefresh} className="btn btn-glass">↻ {t('scans.docs.refresh')}</button>
      </div>
      {docs.length === 0 && <p className="card text-sm">{t('scans.docs.empty')}</p>}
      <div className="flex flex-col gap-2">
        {/* The latest five open; the rest behind one control (ADR-0053's "current open, rest folded") */}
        <FoldedList items={docs} visible={5} render={d => {
          const status = statusLabel(d.status, t)
          const corrected = d.state === 'filed' && d.filedSubject && d.filedSubject !== d.subject
          return (
            <details key={d.id} className="card !py-1 group">
              <summary className="py-2 flex items-start gap-2 cursor-pointer list-none">
                <span className="flex-1 min-w-0">
                  <span className="block text-sm font-semibold">
                    {d.childId
                      ? <span style={{ color: colors[d.childId] }}>{nameOf(d.childId)}</span>
                      : t('scans.docs.noChild')}
                    {' · '}{d.subject ?? '—'}
                  </span>
                  <span className="block text-xs text-gray-600">
                    {[formatWhen(d.scannedAt, locale), d.docType && docTypeLabel(d.docType, t), d.subject && `${Math.round(d.confidence * 100)} %`].filter(Boolean).join(' · ')}
                  </span>
                  <span className={`chip mt-1 ${status.className}`}>{status.text}</span>
                  <span className="chip mt-1 ml-1.5 bg-gray-100 text-gray-800">{stateLabel(d.state, t)}</span>
                </span>
                <span aria-hidden="true" className="text-xl text-gray-500 transition-transform group-open:rotate-90">›</span>
              </summary>
              <div className="pt-2 pb-3 border-t border-gray-200 text-sm flex flex-col gap-2">
                {d.state === 'pending' && (
                  <Field label={t('scans.docs.assignTo')}>
                    <select className="field" value={d.childId ?? ''} disabled={busy} onChange={e => onAssign(d.id, e.target.value || null)}>
                      <option value="">— {t('scans.docs.noChild')} —</option>
                      {rules.children.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
                    </select>
                  </Field>
                )}
                {d.state === 'filed' && d.filedPath && (
                  <div>
                    <Rich text={t('scans.docs.filedIn')} nodes={{ subject: <b>{d.filedSubject}</b> }} />
                    {corrected
                      ? <> — <span className="text-amber-800">
                          {t('scans.docs.corrected', { subject: d.subject ?? t('scans.docs.nothing') })}
                        </span></>
                      : ` — ${t('scans.docs.accepted')}`}
                    <p className="font-mono text-xs text-gray-600 break-words">{d.filedPath}</p>
                  </div>
                )}
                {d.state === 'trashed' && (
                  <div>
                    {t('scans.docs.trashedAt', { date: d.trashedAt ? formatWhen(d.trashedAt, locale) : '' })}
                    {' — '}
                    {d.purgeAt
                      ? t('scans.docs.purgeAt', { date: formatWhen(d.purgeAt, locale) })
                      : t('scans.docs.keptForever')}
                    {d.filedPath && <p className="font-mono text-xs text-gray-600 break-words">{t('scans.docs.returnsTo', { path: d.filedPath })}</p>}
                  </div>
                )}
                {d.reasons.length === 0 && <p className="text-gray-600">{t('scans.docs.noWord')}</p>}
                {d.reasons.length > 0 && <ul>{d.reasons.map(reason => <li key={reason}>• {reasonText(reason, t, locale, rules.children)}</li>)}</ul>}
                {d.alternatives.length > 0 && <p>{t('scans.docs.alternatives', { subjects: d.alternatives.join(', ') })}</p>}
                <p className="font-mono text-xs text-gray-600 break-words">{d.filename}</p>
                {d.state === 'pending' && (
                  <button
                    disabled={busy} className="btn btn-softbad" title={t('scans.docs.trashHelp')}
                    onClick={async () => { if (await ask(t('scans.docs.confirmTrash'), { yes: t('common.delete'), danger: true })) onTrash(d.id) }}
                  >
                    🗑 {t('common.delete')}
                  </button>
                )}
                {d.state === 'filed' && (
                  <>
                    <button
                      disabled={busy} className="btn btn-softbad"
                      onClick={async () => { if (await ask(t('scans.docs.confirmTrashFiled'), { yes: t('common.delete'), danger: true })) onTrash(d.id) }}
                    >
                      🗑 {t('scans.docs.trashFiled')}
                    </button>
                    <p className="text-xs text-gray-600">{t('scans.docs.trashFiledNote')}</p>
                  </>
                )}
                {d.state === 'trashed' && (
                  <button disabled={busy} onClick={() => onRestore(d.id)} className="btn btn-soft">↩ {t('scans.docs.restore')}</button>
                )}
              </div>
            </details>
          )
        }} />
      </div>
    </Section>
  )
}

// ─── database schema (ADR-0025) — this module's own SQLite database ────────────────

function CourseFolders({ courses, colors, busy, onToggle, onReset }: {
  courses: Courses
  colors: Record<string, string>
  busy: boolean
  onToggle: (childId: string, subject: string, folder: string) => void
  onReset: () => void
}) {
  const t = useT()
  const edited = courses.children.some(c => c.subjects.some(s => s.override))
  return (
    <Section fold="scans.folders" icon="📁" title={t('scans.folders.title')} help={t('scans.folders.help')}>
      <div className="flex flex-col gap-2">
        {courses.children.map(child => {
          const unmatched = child.subjects.filter(s => s.effective.length === 0).length
          return (
            <details key={child.id} className="card !py-1">
              <summary className="min-h-[3rem] cursor-pointer flex items-center gap-2 text-base font-bold list-none">
                <span className="flex-1" style={{ color: colors[child.id] }}>{child.name}</span>
                <span className="text-sm text-gray-600 font-normal">
                  {child.folders.length === 0
                    ? t('scans.folders.noneYet')
                    : t('scans.folders.count', { count: child.folders.length })} ▾
                </span>
              </summary>
              {child.folders.length === 0 ? <p className="pb-3 text-sm">{t('scans.folders.noneHelp')}</p> : (
                <div className="pb-3 divide-y divide-gray-200">
                  {child.subjects.map(s => (
                    <div key={s.name} className="py-3">
                      <p className="mb-2 text-sm font-semibold">
                        {s.name}
                        {s.override && <span className="ml-1 text-indigo-700" title={t('scans.folders.edited')}>✎</span>}
                        {s.effective.length === 0 && <span className="font-normal text-gray-600"> · {t('scans.folders.none')}</span>}
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {child.folders.map(folder => {
                          const on = s.effective.includes(folder)
                          return (
                            <button
                              key={folder} disabled={busy} aria-pressed={on} onClick={() => onToggle(child.id, s.name, folder)}
                              className={`rounded-xl px-3 text-sm border ${on ? 'bg-indigo-600 border-indigo-600 text-white' : 'border-gray-300 text-gray-800'}`}
                            >
                              {folder}
                            </button>
                          )
                        })}
                      </div>
                    </div>
                  ))}
                  {unmatched > 0 && <p className="pt-3 text-xs text-gray-600">{t('scans.folders.unmatched', { count: unmatched })}</p>}
                </div>
              )}
            </details>
          )
        })}
        {edited && <button disabled={busy} onClick={onReset} className="btn btn-glass">↺ {t('scans.folders.reset')}</button>}
      </div>
    </Section>
  )
}

function ClassifySchemaSection() {
  const t = useT()
  const [status, setStatus] = useState<SchemaStatus | null>(null)
  const [applying, setApplying] = useState(false)

  const reload = useCallback(() => {
    fetchSchemaStatus().then(setStatus).catch(() => setStatus(null))
  }, [])

  useEffect(() => { reload() }, [reload])

  const apply = async () => {
    if (!await ask(t('scans.database.confirm'), { yes: t('scans.database.update') })) return
    setApplying(true)
    try {
      const res = await fetch(`${CLASSIFY_API}/admin/schema/upgrade`, { method: 'POST' })
      if (!res.ok) tell(t('scans.database.failed'))
      reload()
    } finally {
      setApplying(false)
    }
  }

  if (status === null || (status.upToDate && status.blocked.length === 0)) return null

  return (
    <div className="card mb-4 flex flex-col gap-3">
      <h3 className="text-base font-bold">🗄️ {t('scans.database.title')}</h3>
      {status.pending.length > 0 && (
        <>
          <p className="text-sm">
            {t('scans.database.behind', { count: status.pending.length })}
          </p>
          <ul className="text-xs font-mono bg-gray-100 rounded-lg p-2 break-words">
            {status.pending.map(p => (
              <li key={`${p.table}.${p.column}`}>
                <code>ALTER TABLE {p.table} ADD COLUMN {p.definition}</code>
              </li>
            ))}
          </ul>
          <button
            disabled={applying}
            onClick={apply}
            className="btn btn-main"
          >
            {applying ? t('database.working') : t('scans.database.update')}
          </button>
        </>
      )}
      {status.blocked.length > 0 && (
        <div className="text-sm text-red-700">
          <p className="font-semibold">{t('database.manualTitle')}</p>
          <ul className="font-mono mt-1">
            {status.blocked.map(b => (
              <li key={`${b.table}.${b.column}`}>{b.table}.{b.column} — {b.reason}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

// ─── the section ────────────────────────────────────────────────────────────────────

// `sub` picks what shows (ADR-0065): the latest documents, or the rules that sort them. Both stay
// mounted, so a half-typed rule survives a look at the documents.
export default function ClassifyManager({ children, sub }: { children: ChildColor[]; sub: 'documents' | 'rules' }) {
  const t = useT()
  const [rules, setRules] = useState<Rules | null>(null)
  const [courses, setCourses] = useState<Courses | null>(null)
  const [docs, setDocs] = useState<ScanDoc[]>([])
  const [reachable, setReachable] = useState<'checking' | 'ok' | 'down'>('checking')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)

  const colors = Object.fromEntries(children.map(c => [c.id, c.color]))

  const reload = useCallback(() => {
    // Courses is optional: an older module without the endpoint just hides the card.
    Promise.all([fetchRules(), fetchDocuments(), fetchCourses().catch(() => null)])
      .then(([r, d, c]) => { setRules(r); setDocs(d); setCourses(c); setReachable('ok') })
      .catch(() => setReachable('down'))
  }, [])

  useEffect(() => { reload() }, [reload])

  const reviewed = (r: Reclassified) => t('scans.reviewed', { count: r.checked, changed: r.changed })
  const describe = (saved: string, r: Reclassified) => (r.checked === 0 ? saved : `${saved} ${reviewed(r)}`)

  const apply = async (send: () => Promise<SaveResult>) => {
    setBusy(true)
    setMessage(null)
    const result = await send()
    if (result.ok) {
      setRules(result.rules)
      setMessage({ kind: 'ok', text: describe(t('scans.rulesSaved'), result.reclassified) })
      fetchDocuments().then(setDocs).catch(() => undefined)
    } else {
      setMessage({ kind: 'error', text: result.error })
      reload() // show what is really stored, not the edit that was refused
    }
    setBusy(false)
  }

  const save = (next: Rules) => apply(() => sendRules(t, 'PUT', toOverrides(next)))

  const applyCourses = async (send: () => Promise<CourseSave>) => {
    setBusy(true)
    setMessage(null)
    const result = await send()
    if (result.ok) {
      setCourses(result.courses)
      setMessage({ kind: 'ok', text: describe(t('scans.foldersSaved'), result.reclassified) })
      fetchDocuments().then(setDocs).catch(() => undefined)
    } else {
      setMessage({ kind: 'error', text: result.error })
      reload()
    }
    setBusy(false)
  }

  const assign = async (docId: string, childId: string | null) => {
    setBusy(true)
    setMessage(null)
    const result = await assignChild(t, docId, childId)
    if (result.ok) {
      setDocs(await fetchDocuments())
    } else {
      setMessage({ kind: 'error', text: result.error })
    }
    setBusy(false)
  }

  const documentAction = async (docId: string, action: 'trash' | 'restore') => {
    setBusy(true)
    setMessage(null)
    const result = await postDocumentAction(t, docId, action)
    if (result.ok) {
      setMessage({
        kind: 'ok',
        text: action === 'trash' ? t('scans.trashed') : t('scans.restored'),
      })
      setDocs(await fetchDocuments())
    } else {
      setMessage({ kind: 'error', text: result.error })
    }
    setBusy(false)
  }

  const reclassify = async () => {
    setBusy(true)
    setMessage(null)
    try {
      const res = await fetch(`${CLASSIFY_API}/admin/documents/reclassify`, { method: 'POST' })
      if (!res.ok) throw new Error(String(res.status))
      const r: Reclassified = await res.json()
      setMessage({ kind: 'ok', text: reviewed(r) })
      setDocs(await fetchDocuments())
    } catch {
      setMessage({ kind: 'error', text: t('scans.reclassifyFailed') })
    }
    setBusy(false)
  }

  if (reachable === 'down') {
    return (
      <div className="card text-sm">
        <Rich
          text={t('scans.down')}
          nodes={{
            url: <code className="font-mono">{CLASSIFY_API}</code>,
            container: <code className="font-mono">kids-tada-scanner-classifier</code>,
            profiles: <code className="font-mono">COMPOSE_PROFILES=scan,classify</code>,
          }}
        />
      </div>
    )
  }

  if (!rules) return <p className="card text-sm">{t('common.loading')}</p>

  return (
    <>
      {message && <div className="card mb-3"><Note ok={message.kind === 'ok'}>{message.text}</Note></div>}

      <div className={sub === 'rules' ? '' : 'hidden'}>
        <p className="mb-5 text-sm text-white/90">{t('scans.help')}</p>
      <ChildrenNames
        rules={rules} colors={colors} busy={busy}
        onAdd={(id, alias) => save(addAlias(rules, id, alias))}
        onRemove={(id, alias) => save(removeAlias(rules, id, alias))}
        onForce={(id, forced) => save(setForced(rules, id, forced))}
      />

      <SubjectWords
        rules={rules} busy={busy}
        onEdit={save}
        onCreate={(name, word) => save(addSubject(rules, name, word))}
        onReset={subject => save(resetSubject(rules, subject))}
      />

      {courses?.enabled && (
        <CourseFolders
          courses={courses} colors={colors} busy={busy}
          onToggle={(childId, subject, folder) =>
            applyCourses(() => sendCourses(t, 'PUT', toggleFolder(courses, childId, subject, folder)))}
          onReset={async () => {
            if (await ask(t('scans.confirmResetFolders'), { yes: t('scans.folders.reset') })) {
              applyCourses(() => sendCourses(t, 'DELETE'))
            }
          }}
        />
      )}

      <ClassifySchemaSection />

      {rules.customised && (
        <button
          disabled={busy}
          onClick={async () => {
            if (await ask(t('scans.confirmResetAll'), { yes: t('scans.resetAll'), danger: true })) {
              apply(() => sendRules(t, 'DELETE'))
            }
          }}
          className="btn btn-glass w-full mb-4"
        >
          ↺ {t('scans.resetAll')}
        </button>
      )}
      </div>

      <div className={sub === 'documents' ? '' : 'hidden'}>
        <RecentDocuments
          docs={docs} rules={rules} colors={colors} busy={busy}
          onReclassify={reclassify} onRefresh={reload} onAssign={assign}
          onTrash={id => documentAction(id, 'trash')} onRestore={id => documentAction(id, 'restore')}
        />
      </div>
    </>
  )
}
