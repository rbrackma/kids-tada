import { useCallback, useEffect, useState } from 'react'
import { useLocale } from '@kids-tada/i18n'
import { FoldedList, Rich } from '../ui'
import { useT, type T } from '../i18n'
import { fr } from '../i18n/fr'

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
    <div className="flex items-center gap-2 mt-2">
      <input
        type="text"
        className="flex-1 min-w-0 border rounded-lg px-3 py-1.5 text-sm"
        placeholder={placeholder}
        value={value}
        disabled={disabled}
        onChange={e => setValue(e.target.value)}
        onKeyDown={e => e.key === 'Enter' && submit()}
      />
      <button
        disabled={disabled || !value.trim()}
        onClick={submit}
        className="shrink-0 text-xs px-3 py-2 rounded-lg bg-blue-500 text-white hover:bg-blue-600 font-semibold
          disabled:bg-gray-200 disabled:text-gray-400 transition-colors"
      >
        {buttonLabel}
      </button>
    </div>
  )
}

function Chip({ word, onRemove, onRestore, disabled }: {
  word: Word; disabled: boolean; onRemove: () => void; onRestore: () => void
}) {
  const t = useT()
  if (word.removed) {
    return (
      <button
        disabled={disabled}
        onClick={onRestore}
        title={t('scans.words.restore')}
        className="text-xs px-2.5 py-1 rounded-full bg-gray-100 text-gray-400 line-through hover:bg-gray-200"
      >
        {word.word} ↺
      </button>
    )
  }
  const style = word.source === 'custom' ? 'bg-blue-100 text-blue-800' : 'bg-gray-200 text-gray-700'
  return (
    <span className={`inline-flex items-center gap-1 text-xs pl-2.5 pr-1.5 py-1 rounded-full ${style}`}>
      {word.word}
      <button
        disabled={disabled}
        onClick={onRemove}
        title={word.source === 'custom' ? t('scans.words.deleteWord') : t('scans.words.removeWord')}
        className="font-bold opacity-60 hover:opacity-100 px-0.5"
      >
        ×
      </button>
    </span>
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
    <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4">
      <h3 className="text-sm font-semibold text-gray-700 mb-1">{t('scans.names.title')}</h3>
      <p className="text-xs text-gray-500 mb-3">
        {t('scans.names.help')}
      </p>
      {rules.children.length === 0 && (
        <p className="text-xs text-gray-400">
          {t('scans.names.noChild')}
        </p>
      )}
      <div className="flex flex-col gap-3">
        {rules.children.map(child => (
          <div key={child.id}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-semibold w-24 shrink-0 truncate" style={{ color: colors[child.id] }}>
                {child.name}
              </span>
              {child.aliases.map(alias => (
                <span key={alias} className="inline-flex items-center gap-1 text-xs pl-2.5 pr-1.5 py-1 rounded-full bg-blue-100 text-blue-800">
                  {alias}
                  <button
                    disabled={busy}
                    onClick={() => onRemove(child.id, alias)}
                    title={t('scans.names.delete')}
                    className="font-bold opacity-60 hover:opacity-100 px-0.5"
                  >
                    ×
                  </button>
                </span>
              ))}
              {child.aliases.length === 0 && <span className="text-xs text-gray-400">{t('scans.names.none')}</span>}
            </div>
            <AddInput
              placeholder={t('scans.names.placeholder', { name: child.name })}
              buttonLabel={`＋ ${t('common.add')}`}
              disabled={busy}
              onAdd={value => onAdd(child.id, value)}
            />
            <label className="flex items-start gap-1.5 text-xs text-gray-500 mt-1.5 cursor-pointer">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={child.forced}
                disabled={busy || (hasForced && !child.forced)}
                onChange={e => onForce(child.id, e.target.checked)}
              />
              <span>
                {t('scans.names.forced', { name: child.name })}
                {hasForced && !child.forced && ` ${t('scans.names.forcedElsewhere')}`}
              </span>
            </label>
          </div>
        ))}
      </div>
    </div>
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
    <div className="mb-3">
      <div className="text-xs font-semibold text-gray-700">{title}</div>
      <div className="text-xs text-gray-400 mb-1.5">{hint}</div>
      <div className="flex flex-wrap gap-1.5">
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
      <AddInput placeholder={t('scans.words.addPlaceholder')} buttonLabel={`＋ ${t('common.add')}`} disabled={busy} onAdd={word => onAdd(kind, word)} />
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
    <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4">
      <h3 className="text-sm font-semibold text-gray-700 mb-1">{t('scans.words.title')}</h3>
      <p className="text-xs text-gray-500 mb-3">
        <Rich
          text={t('scans.words.help')}
          nodes={{ strong: <b>{t('scans.words.strongWord')}</b>, keyword: <b>{t('scans.words.keyword')}</b> }}
        />
      </p>

      <div className="flex items-center gap-2 mb-3">
        <select
          className="flex-1 border rounded-lg px-3 py-2 text-sm"
          value={subject.name}
          onChange={e => setSelected(e.target.value)}
        >
          {rules.subjects.map(s => (
            <option key={s.name} value={s.name}>
              {s.name}{s.customised ? ' ✎' : ''}{s.builtin ? '' : ` ${t('scans.words.yours')}`}
            </option>
          ))}
        </select>
        {(subject.customised || !subject.builtin) && (
          <button
            disabled={busy}
            onClick={() => onReset(subject.name)}
            className="shrink-0 text-xs px-3 py-2 rounded-lg bg-gray-100 text-gray-600 hover:bg-gray-200 font-semibold"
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

      <div className="border-t pt-3 mt-1">
        <div className="text-xs font-semibold text-gray-700 mb-1">{t('scans.words.newTitle')}</div>
        <p className="text-xs text-gray-400 mb-2">
          {t('scans.words.newHelp')}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text" className="flex-1 min-w-[8rem] border rounded-lg px-3 py-1.5 text-sm" placeholder={t('scans.words.newName')}
            value={newName} disabled={busy} onChange={e => setNewName(e.target.value)}
          />
          <input
            type="text" className="flex-1 min-w-[8rem] border rounded-lg px-3 py-1.5 text-sm" placeholder={t('scans.words.newWord')}
            value={newWord} disabled={busy} onChange={e => setNewWord(e.target.value)}
          />
          <button
            disabled={busy || !newName.trim() || !newWord.trim()}
            onClick={() => { onCreate(newName, newWord); setNewName(''); setNewWord(''); setSelected(newName.trim()) }}
            className="shrink-0 text-xs px-3 py-2 rounded-lg bg-blue-500 text-white hover:bg-blue-600 font-semibold
              disabled:bg-gray-200 disabled:text-gray-400"
          >
            ＋ {t('scans.words.create')}
          </button>
        </div>
      </div>
    </div>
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
    <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4">
      <div className="flex items-center justify-between gap-2 mb-1">
        <h3 className="text-sm font-semibold text-gray-700">{t('scans.docs.title')}</h3>
        <div className="flex gap-2">
          <button
            disabled={busy || pending === 0}
            onClick={onReclassify}
            title={t('scans.docs.reclassifyHelp')}
            className="text-xs px-3 py-1.5 rounded-lg bg-blue-500 text-white hover:bg-blue-600 font-semibold
              disabled:bg-gray-200 disabled:text-gray-400"
          >
            🔄 {t('scans.docs.reclassify', { count: pending })}
          </button>
          <button
            disabled={busy}
            onClick={onRefresh}
            className="text-xs px-3 py-1.5 rounded-lg bg-gray-100 text-gray-600 hover:bg-gray-200 font-semibold"
          >
            {t('scans.docs.refresh')}
          </button>
        </div>
      </div>
      <p className="text-xs text-gray-500 mb-3">
        {t('scans.docs.help')}
      </p>
      {docs.length === 0 && (
        <p className="text-xs text-gray-400">{t('scans.docs.empty')}</p>
      )}
      <div className="flex flex-col divide-y">
        {/* The latest five open; the rest behind one control (ADR-0053's "current open, rest folded") */}
        <FoldedList items={docs} visible={5} render={d => {
          const status = statusLabel(d.status, t)
          const corrected = d.state === 'filed' && d.filedSubject && d.filedSubject !== d.subject
          return (
            <details key={d.id} className="py-2">
              <summary className="flex flex-wrap items-center gap-x-2 gap-y-1 cursor-pointer text-sm list-none">
                <span className="text-xs text-gray-500 w-24 shrink-0">{formatWhen(d.scannedAt, locale)}</span>
                <span className={`text-xs px-2 py-0.5 rounded-full font-semibold ${status.className}`}>{status.text}</span>
                {d.childId
                  ? <span className="text-sm font-semibold" style={{ color: colors[d.childId] }}>{nameOf(d.childId)}</span>
                  : <span className="text-xs text-gray-400">{t('scans.docs.noChild')}</span>}
                <span className="text-gray-800">{d.subject ?? '—'}</span>
                {d.subject && <span className="text-xs text-gray-400">{Math.round(d.confidence * 100)} %</span>}
                {d.docType && <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 text-gray-600">{docTypeLabel(d.docType, t)}</span>}
                <span className="ml-auto text-xs text-gray-400">{stateLabel(d.state, t)}</span>
                {d.state === 'pending' && (
                  <button
                    disabled={busy}
                    onClick={e => {
                      e.preventDefault()
                      e.stopPropagation()
                      if (window.confirm(t('scans.docs.confirmTrash'))) {
                        onTrash(d.id)
                      }
                    }}
                    title={t('scans.docs.trashHelp')}
                    className="text-xs px-2 py-1 rounded-lg bg-red-50 text-red-600 hover:bg-red-100 disabled:opacity-40"
                  >
                    🗑️ {t('common.delete')}
                  </button>
                )}
                {d.state === 'trashed' && (
                  <button
                    disabled={busy}
                    onClick={e => {
                      e.preventDefault()
                      e.stopPropagation()
                      onRestore(d.id)
                    }}
                    className="text-xs px-2 py-1 rounded-lg bg-blue-50 text-blue-700 hover:bg-blue-100 disabled:opacity-40"
                  >
                    ↩ {t('scans.docs.restore')}
                  </button>
                )}
              </summary>
              <div className="mt-2 ml-1 pl-3 border-l-2 border-gray-200 text-xs text-gray-600 flex flex-col gap-1">
                <div className="font-mono text-gray-400">{d.filename}</div>
                {d.state === 'filed' && d.filedPath && (
                  <div>
                    <Rich text={t('scans.docs.filedIn')} nodes={{ subject: <b>{d.filedSubject}</b> }} />
                    {corrected
                      ? <> — <span className="text-amber-700">
                          {t('scans.docs.corrected', { subject: d.subject ?? t('scans.docs.nothing') })}
                        </span></>
                      : ` — ${t('scans.docs.accepted')}`}
                    <div className="font-mono text-gray-400">{d.filedPath}</div>
                  </div>
                )}
                {d.reasons.length === 0 && <div className="text-gray-400">{t('scans.docs.noWord')}</div>}
                {d.reasons.map(reason => <div key={reason}>• {reasonText(reason, t, locale, rules.children)}</div>)}
                {d.alternatives.length > 0 && <div>{t('scans.docs.alternatives', { subjects: d.alternatives.join(', ') })}</div>}
                {d.state === 'filed' && (
                  <div className="flex flex-wrap items-center gap-2 mt-1">
                    <button
                      disabled={busy}
                      onClick={() => {
                        if (window.confirm(t('scans.docs.confirmTrashFiled'))) onTrash(d.id)
                      }}
                      className="text-xs px-2 py-1 rounded-lg bg-red-50 text-red-600 hover:bg-red-100 disabled:opacity-40"
                    >
                      🗑️ {t('scans.docs.trashFiled')}
                    </button>
                    <span className="text-gray-400">{t('scans.docs.trashFiledNote')}</span>
                  </div>
                )}
                {d.state === 'trashed' && (
                  <div>
                    {t('scans.docs.trashedAt', { date: d.trashedAt ? formatWhen(d.trashedAt, locale) : '' })}
                    {' — '}
                    {d.purgeAt
                      ? t('scans.docs.purgeAt', { date: formatWhen(d.purgeAt, locale) })
                      : t('scans.docs.keptForever')}
                    {d.filedPath && <div className="font-mono text-gray-400">{t('scans.docs.returnsTo', { path: d.filedPath })}</div>}
                  </div>
                )}
                {d.state === 'pending' && (
                  <div className="flex items-center gap-2 mt-1">
                    <span>{t('scans.docs.assignTo')}</span>
                    <select
                      className="border rounded-lg px-2 py-1 text-xs text-gray-700"
                      value={d.childId ?? ''}
                      disabled={busy}
                      onChange={e => onAssign(d.id, e.target.value || null)}
                    >
                      <option value="">— {t('scans.docs.noChild')} —</option>
                      {rules.children.map(c => (
                        <option key={c.id} value={c.id}>{c.name}</option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
            </details>
          )
        }} />
      </div>
    </div>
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
    <div className="bg-white rounded-2xl px-4 py-4 shadow mb-4 flex flex-col gap-3">
      <h3 className="text-sm font-semibold text-gray-700">📁 {t('scans.folders.title')}</h3>
      <p className="text-xs text-gray-500">
        {t('scans.folders.help')}
      </p>
      {courses.children.map(child => {
        const unmatched = child.subjects.filter(s => s.effective.length === 0).length
        return (
          <details key={child.id} className="border border-gray-100 rounded-xl">
            <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-gray-700 flex items-center gap-2">
              <span
                className="inline-block w-2.5 h-2.5 rounded-full"
                style={{ background: colors[child.id] ?? '#9ca3af' }}
              />
              {child.name}
              <span className="text-xs text-gray-400 font-normal">
                {child.folders.length === 0
                  ? t('scans.folders.noneYet')
                  : t('scans.folders.count', { count: child.folders.length })}
              </span>
            </summary>
            {child.folders.length === 0 ? (
              <p className="px-3 pb-3 text-xs text-gray-500">
                {t('scans.folders.noneHelp')}
              </p>
            ) : (
              <div className="px-3 pb-3 flex flex-col gap-2">
                {child.subjects.map(s => (
                  <div key={s.name} className="flex flex-wrap items-center gap-1.5">
                    <span className="text-xs text-gray-600 w-40 shrink-0">
                      {s.name}
                      {s.override && <span className="ml-1 text-blue-500" title={t('scans.folders.edited')}>✎</span>}
                    </span>
                    {child.folders.map(folder => {
                      const on = s.effective.includes(folder)
                      return (
                        <button
                          key={folder}
                          disabled={busy}
                          onClick={() => onToggle(child.id, s.name, folder)}
                          className={`text-xs px-2 py-1 rounded-full border ${
                            on
                              ? 'bg-blue-500 border-blue-500 text-white'
                              : 'bg-white border-gray-200 text-gray-500 hover:border-blue-300'
                          }`}
                        >
                          {folder}
                        </button>
                      )
                    })}
                    {s.effective.length === 0 && (
                      <span className="text-xs text-gray-400 italic">{t('scans.folders.none')}</span>
                    )}
                  </div>
                ))}
                {unmatched > 0 && (
                  <p className="text-xs text-gray-400 mt-1">
                    {t('scans.folders.unmatched', { count: unmatched })}
                  </p>
                )}
              </div>
            )}
          </details>
        )
      })}
      {edited && (
        <button
          disabled={busy}
          onClick={onReset}
          className="text-xs px-3 py-2 rounded-lg bg-gray-100 text-gray-600 hover:bg-gray-200 font-semibold self-start"
        >
          ↺ {t('scans.folders.reset')}
        </button>
      )}
    </div>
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
    if (!window.confirm(t('scans.database.confirm'))) return
    setApplying(true)
    try {
      const res = await fetch(`${CLASSIFY_API}/admin/schema/upgrade`, { method: 'POST' })
      if (!res.ok) window.alert(t('scans.database.failed'))
      reload()
    } finally {
      setApplying(false)
    }
  }

  if (status === null || (status.upToDate && status.blocked.length === 0)) return null

  return (
    <div className="bg-white rounded-2xl px-4 py-4 shadow mb-4 flex flex-col gap-3">
      <h3 className="text-sm font-semibold text-gray-700">🗄️ {t('scans.database.title')}</h3>
      {status.pending.length > 0 && (
        <>
          <p className="text-xs text-gray-500">
            {t('scans.database.behind', { count: status.pending.length })}
          </p>
          <ul className="text-xs font-mono text-gray-500 bg-gray-50 rounded-lg p-2">
            {status.pending.map(p => (
              <li key={`${p.table}.${p.column}`}>
                <code>ALTER TABLE {p.table} ADD COLUMN {p.definition}</code>
              </li>
            ))}
          </ul>
          <button
            disabled={applying}
            onClick={apply}
            className={`text-xs px-3 py-2 rounded-lg font-semibold self-start ${
              applying ? 'bg-gray-100 text-gray-400' : 'bg-blue-500 text-white hover:bg-blue-600'
            }`}
          >
            {applying ? t('database.working') : t('scans.database.update')}
          </button>
        </>
      )}
      {status.blocked.length > 0 && (
        <div className="text-xs text-red-600">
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
      <section className="mb-8">
        <h2 className="text-lg font-semibold text-white mb-3">🗂️ {t('scans.title')}</h2>
        <div className="bg-white rounded-2xl px-4 py-3 shadow text-sm text-gray-500">
          <Rich
            text={t('scans.down')}
            nodes={{
              url: <code className="font-mono">{CLASSIFY_API}</code>,
              container: <code className="font-mono">kids-tada-scanner-classifier</code>,
              profiles: <code className="font-mono">COMPOSE_PROFILES=scan,classify</code>,
            }}
          />
        </div>
      </section>
    )
  }

  if (!rules) {
    return (
      <section className="mb-8">
        <h2 className="text-lg font-semibold text-white mb-3">🗂️ {t('scans.title')}</h2>
        <div className="text-sm text-white/50">{t('common.loading')}</div>
      </section>
    )
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🗂️ {t('scans.title')}</h2>
      <p className="text-xs text-white/50 mb-3">
        {t('scans.help')}
      </p>

      {message && (
        <div className={`rounded-xl px-4 py-2 text-sm mb-3 ${
          message.kind === 'ok' ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'
        }`}>
          {message.text}
        </div>
      )}

      <div className={sub === 'rules' ? '' : 'hidden'}>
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
          onReset={() => {
            if (window.confirm(t('scans.confirmResetFolders'))) {
              applyCourses(() => sendCourses(t, 'DELETE'))
            }
          }}
        />
      )}

      <ClassifySchemaSection />

      {rules.customised && (
        <button
          disabled={busy}
          onClick={() => {
            if (window.confirm(t('scans.confirmResetAll'))) {
              apply(() => sendRules(t, 'DELETE'))
            }
          }}
          className="text-xs px-3 py-2 rounded-lg bg-white/10 text-white/70 hover:bg-white/20 font-semibold"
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
    </section>
  )
}
