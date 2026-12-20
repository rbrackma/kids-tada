import { useCallback, useEffect, useState } from 'react'
import { FoldedList } from '../ui'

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

async function sendRules(method: 'PUT' | 'DELETE', body?: Overrides): Promise<SaveResult> {
  try {
    const res = await fetch(`${CLASSIFY_API}/admin/rules`, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    })
    if (!res.ok) {
      // A 422 carries the reason in plain words ("subject name 'Autre' is reserved…").
      let detail = `Erreur ${res.status}`
      try {
        const data = await res.json()
        if (typeof data.detail === 'string') detail = data.detail
        else if (Array.isArray(data.detail)) detail = 'Valeur non valide (trop longue ou vide ?)'
      } catch { /* keep the status text */ }
      return { ok: false, error: detail }
    }
    const data = await res.json()
    return { ok: true, rules: data.rules, reclassified: data.reclassified }
  } catch {
    return { ok: false, error: "Le module de classement est injoignable." }
  }
}

async function assignChild(docId: string, childId: string | null): Promise<{ ok: true } | { ok: false; error: string }> {
  try {
    const res = await fetch(`${CLASSIFY_API}/admin/documents/${docId}/child`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ child_id: childId }),
    })
    if (!res.ok) return { ok: false, error: `Erreur ${res.status}` }
    return { ok: true }
  } catch {
    return { ok: false, error: "Le module de classement est injoignable." }
  }
}

// ─── deleting scans (ADR-0040) ──────────────────────────────────────────────────────

type DocumentActionResult = { ok: true } | { ok: false; error: string }

// Delete goes to a trash and restore takes it back: nothing here erases a file.
async function postDocumentAction(
  docId: string, action: 'trash' | 'restore'
): Promise<DocumentActionResult> {
  try {
    const res = await fetch(`${CLASSIFY_API}/admin/documents/${docId}/${action}`, { method: 'POST' })
    if (!res.ok) {
      let detail = `Erreur ${res.status}`
      try {
        const data = await res.json()
        if (typeof data.detail === 'string') detail = data.detail
      } catch { /* keep the status text */ }
      return { ok: false, error: detail }
    }
    return { ok: true }
  } catch {
    return { ok: false, error: "Le module de classement est injoignable." }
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

async function sendCourses(method: 'PUT' | 'DELETE', children?: CourseEdits): Promise<CourseSave> {
  try {
    const res = await fetch(`${CLASSIFY_API}/admin/courses`, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: children ? JSON.stringify({ children }) : undefined,
    })
    if (!res.ok) {
      let detail = `Erreur ${res.status}`
      try {
        const data = await res.json()
        if (typeof data.detail === 'string') detail = data.detail
      } catch { /* keep the status text */ }
      return { ok: false, error: detail }
    }
    const data = await res.json()
    return { ok: true, courses: data.courses, reclassified: data.reclassified }
  } catch {
    return { ok: false, error: "Le module de classement est injoignable." }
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

function formatWhen(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return d.toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

const STATUS_LABEL: Record<string, { text: string; className: string }> = {
  ready: { text: 'Prêt', className: 'bg-green-100 text-green-700' },
  needs_child: { text: 'Enfant inconnu', className: 'bg-amber-100 text-amber-700' },
  needs_subject: { text: 'Matière inconnue', className: 'bg-amber-100 text-amber-700' },
  needs_review: { text: 'À vérifier', className: 'bg-red-100 text-red-700' },
  no_text: { text: 'Aucun texte lu', className: 'bg-gray-100 text-gray-600' },
}

const STATE_LABEL: Record<string, string> = {
  pending: 'En attente', filed: 'Rangé', gone: 'Disparu', trashed: 'Corbeille',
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
  if (word.removed) {
    return (
      <button
        disabled={disabled}
        onClick={onRestore}
        title="Retiré — cliquer pour le remettre"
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
        title={word.source === 'custom' ? 'Supprimer ce mot' : 'Retirer ce mot (il pourra être remis)'}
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
  const hasForced = rules.children.some(c => c.forced)
  return (
    <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4">
      <h3 className="text-sm font-semibold text-gray-700 mb-1">Prénoms et surnoms</h3>
      <p className="text-xs text-gray-500 mb-3">
        Un document est rangé chez un enfant quand son nom y figure. Le prénom affiché sur le
        kiosque est déjà reconnu ; ajoute ici les surnoms, ou le nom complet
        (« Lina Martin ») pour mieux distinguer deux enfants.
      </p>
      {rules.children.length === 0 && (
        <p className="text-xs text-gray-400">
          Aucun enfant connu : le module les demande au backend, qui ne lui a pas répondu.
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
                    title="Supprimer ce surnom"
                    className="font-bold opacity-60 hover:opacity-100 px-0.5"
                  >
                    ×
                  </button>
                </span>
              ))}
              {child.aliases.length === 0 && <span className="text-xs text-gray-400">aucun surnom</span>}
            </div>
            <AddInput
              placeholder={`Surnom ou nom complet de ${child.name}`}
              buttonLabel="＋ Ajouter"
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
                Règle stricte : tout scan est rangé chez {child.name}, sans regarder le nom
                {hasForced && !child.forced && ' (déjà active pour un autre enfant)'}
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
        {subject[kind].length === 0 && <span className="text-xs text-gray-400">aucun</span>}
      </div>
      <AddInput placeholder="Ajouter un mot ou une expression" buttonLabel="＋ Ajouter" disabled={busy} onAdd={word => onAdd(kind, word)} />
    </div>
  )
}

function SubjectWords({ rules, busy, onEdit, onCreate, onReset }: {
  rules: Rules; busy: boolean
  onEdit: (next: Rules) => void
  onCreate: (name: string, firstWord: string) => void
  onReset: (subject: string) => void
}) {
  const [selected, setSelected] = useState<string>(rules.subjects[0]?.name ?? '')
  const [newName, setNewName] = useState('')
  const [newWord, setNewWord] = useState('')

  // A reset can delete the subject being looked at.
  const subject = rules.subjects.find(s => s.name === selected) ?? rules.subjects[0]
  if (!subject) return null

  return (
    <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4">
      <h3 className="text-sm font-semibold text-gray-700 mb-1">Mots par matière</h3>
      <p className="text-xs text-gray-500 mb-3">
        Le classement compte les mots trouvés dans le document : un <b>mot fort</b> (le nom de la
        matière) pèse trois fois plus qu'un <b>mot-clé</b>, et un mot dans les premières lignes
        compte double. Retire un mot qui induit en erreur, ajoute ceux de tes documents.
      </p>

      <div className="flex items-center gap-2 mb-3">
        <select
          className="flex-1 border rounded-lg px-3 py-2 text-sm"
          value={subject.name}
          onChange={e => setSelected(e.target.value)}
        >
          {rules.subjects.map(s => (
            <option key={s.name} value={s.name}>
              {s.name}{s.customised ? ' ✎' : ''}{s.builtin ? '' : ' (à toi)'}
            </option>
          ))}
        </select>
        {(subject.customised || !subject.builtin) && (
          <button
            disabled={busy}
            onClick={() => onReset(subject.name)}
            className="shrink-0 text-xs px-3 py-2 rounded-lg bg-gray-100 text-gray-600 hover:bg-gray-200 font-semibold"
            title={subject.builtin ? 'Revenir aux mots par défaut de cette matière' : 'Supprimer cette matière'}
          >
            {subject.builtin ? '↺ Défaut' : '🗑 Supprimer'}
          </button>
        )}
      </div>

      <WordGroup
        title="Mots forts" hint="Le nom de la matière et ses abréviations" kind="strong" subject={subject} busy={busy}
        onAdd={(kind, word) => onEdit(addWord(rules, subject.name, kind, word))}
        onRemove={(kind, word) => onEdit(removeWord(rules, subject.name, kind, word))}
        onRestore={(kind, word) => onEdit(restoreWord(rules, subject.name, kind, word))}
      />
      <WordGroup
        title="Mots-clés" hint="Le vocabulaire typique de la matière" kind="keywords" subject={subject} busy={busy}
        onAdd={(kind, word) => onEdit(addWord(rules, subject.name, kind, word))}
        onRemove={(kind, word) => onEdit(removeWord(rules, subject.name, kind, word))}
        onRestore={(kind, word) => onEdit(restoreWord(rules, subject.name, kind, word))}
      />

      <div className="border-t pt-3 mt-1">
        <div className="text-xs font-semibold text-gray-700 mb-1">Nouvelle matière</div>
        <p className="text-xs text-gray-400 mb-2">
          Elle devient un dossier et apparaît dans la liste proposée aux enfants.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text" className="flex-1 min-w-[8rem] border rounded-lg px-3 py-1.5 text-sm" placeholder="Nom (ex. Chorale)"
            value={newName} disabled={busy} onChange={e => setNewName(e.target.value)}
          />
          <input
            type="text" className="flex-1 min-w-[8rem] border rounded-lg px-3 py-1.5 text-sm" placeholder="Un premier mot fort"
            value={newWord} disabled={busy} onChange={e => setNewWord(e.target.value)}
          />
          <button
            disabled={busy || !newName.trim() || !newWord.trim()}
            onClick={() => { onCreate(newName, newWord); setNewName(''); setNewWord(''); setSelected(newName.trim()) }}
            className="shrink-0 text-xs px-3 py-2 rounded-lg bg-blue-500 text-white hover:bg-blue-600 font-semibold
              disabled:bg-gray-200 disabled:text-gray-400"
          >
            ＋ Créer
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
  const nameOf = (id: string | null) => rules.children.find(c => c.id === id)?.name ?? id
  const pending = docs.filter(d => d.state === 'pending').length

  return (
    <div className="bg-white rounded-2xl px-4 py-3 shadow mb-4">
      <div className="flex items-center justify-between gap-2 mb-1">
        <h3 className="text-sm font-semibold text-gray-700">Derniers documents</h3>
        <div className="flex gap-2">
          <button
            disabled={busy || pending === 0}
            onClick={onReclassify}
            title="Refaire le classement des documents en attente avec les règles actuelles"
            className="text-xs px-3 py-1.5 rounded-lg bg-blue-500 text-white hover:bg-blue-600 font-semibold
              disabled:bg-gray-200 disabled:text-gray-400"
          >
            🔄 Reclasser ({pending})
          </button>
          <button
            disabled={busy}
            onClick={onRefresh}
            className="text-xs px-3 py-1.5 rounded-lg bg-gray-100 text-gray-600 hover:bg-gray-200 font-semibold"
          >
            Actualiser
          </button>
        </div>
      </div>
      <p className="text-xs text-gray-500 mb-3">
        Ce que le classement a décidé pour chaque scan, et pourquoi. Enregistrer une règle reclasse
        déjà les documents en attente ; les documents rangés ne sont jamais touchés. Un scan
        supprimé va à la corbeille : il peut être restauré ici jusqu'à son effacement définitif.
      </p>
      {docs.length === 0 && (
        <p className="text-xs text-gray-400">Aucun scan pour l'instant.</p>
      )}
      <div className="flex flex-col divide-y">
        {/* The latest five open; the rest behind one control (ADR-0053's "current open, rest folded") */}
        <FoldedList items={docs} visible={5} render={d => {
          const status = STATUS_LABEL[d.status] ?? { text: d.status, className: 'bg-gray-100 text-gray-600' }
          const corrected = d.state === 'filed' && d.filedSubject && d.filedSubject !== d.subject
          return (
            <details key={d.id} className="py-2">
              <summary className="flex flex-wrap items-center gap-x-2 gap-y-1 cursor-pointer text-sm list-none">
                <span className="text-xs text-gray-500 w-24 shrink-0">{formatWhen(d.scannedAt)}</span>
                <span className={`text-xs px-2 py-0.5 rounded-full font-semibold ${status.className}`}>{status.text}</span>
                {d.childId
                  ? <span className="text-sm font-semibold" style={{ color: colors[d.childId] }}>{nameOf(d.childId)}</span>
                  : <span className="text-xs text-gray-400">aucun enfant</span>}
                <span className="text-gray-800">{d.subject ?? '—'}</span>
                {d.subject && <span className="text-xs text-gray-400">{Math.round(d.confidence * 100)} %</span>}
                {d.docType && <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 text-gray-600">{d.docType}</span>}
                <span className="ml-auto text-xs text-gray-400">{STATE_LABEL[d.state] ?? d.state}</span>
                {d.state === 'pending' && (
                  <button
                    disabled={busy}
                    onClick={e => {
                      e.preventDefault()
                      e.stopPropagation()
                      if (window.confirm('Supprimer ce scan ? Il va à la corbeille : tu pourras le restaurer.')) {
                        onTrash(d.id)
                      }
                    }}
                    title="Supprimer (va à la corbeille)"
                    className="text-xs px-2 py-1 rounded-lg bg-red-50 text-red-600 hover:bg-red-100 disabled:opacity-40"
                  >
                    🗑️ Supprimer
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
                    ↩ Restaurer
                  </button>
                )}
              </summary>
              <div className="mt-2 ml-1 pl-3 border-l-2 border-gray-200 text-xs text-gray-600 flex flex-col gap-1">
                <div className="font-mono text-gray-400">{d.filename}</div>
                {d.state === 'filed' && d.filedPath && (
                  <div>
                    Rangé dans <b>{d.filedSubject}</b>
                    {corrected ? <> — <span className="text-amber-700">corrigé, proposé : {d.subject ?? 'rien'}</span></> : ' — proposition acceptée'}
                    <div className="font-mono text-gray-400">{d.filedPath}</div>
                  </div>
                )}
                {d.reasons.length === 0 && <div className="text-gray-400">Aucun mot reconnu.</div>}
                {d.reasons.map(reason => <div key={reason}>• {reason}</div>)}
                {d.alternatives.length > 0 && <div>Aussi envisagé : {d.alternatives.join(', ')}</div>}
                {d.state === 'filed' && (
                  <div className="flex flex-wrap items-center gap-2 mt-1">
                    <button
                      disabled={busy}
                      onClick={() => {
                        if (window.confirm(
                          'Supprimer ce document rangé ? Il quitte le dossier de l\'enfant, donc aussi son OneDrive '
                          + '(dans la corbeille OneDrive). Une copie reste dans la corbeille ici : tu pourras le restaurer.'
                        )) onTrash(d.id)
                      }}
                      className="text-xs px-2 py-1 rounded-lg bg-red-50 text-red-600 hover:bg-red-100 disabled:opacity-40"
                    >
                      🗑️ Supprimer ce document rangé
                    </button>
                    <span className="text-gray-400">Il sera aussi retiré du OneDrive de l'enfant.</span>
                  </div>
                )}
                {d.state === 'trashed' && (
                  <div>
                    Supprimé {d.trashedAt ? formatWhen(d.trashedAt) : ''}
                    {' — '}
                    {d.purgeAt
                      ? <>effacé définitivement le {formatWhen(d.purgeAt)}</>
                      : 'conservé dans la corbeille sans limite'}
                    {d.filedPath && <div className="font-mono text-gray-400">Retournera dans : {d.filedPath}</div>}
                  </div>
                )}
                {d.state === 'pending' && (
                  <div className="flex items-center gap-2 mt-1">
                    <span>Assigner à :</span>
                    <select
                      className="border rounded-lg px-2 py-1 text-xs text-gray-700"
                      value={d.childId ?? ''}
                      disabled={busy}
                      onChange={e => onAssign(d.id, e.target.value || null)}
                    >
                      <option value="">— aucun enfant —</option>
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
  const edited = courses.children.some(c => c.subjects.some(s => s.override))
  return (
    <div className="bg-white rounded-2xl px-4 py-4 shadow mb-4 flex flex-col gap-3">
      <h3 className="text-sm font-semibold text-gray-700">📁 Dossiers par matière</h3>
      <p className="text-xs text-gray-500">
        Le module classe chaque scan dans un dossier existant de l'enfant, jamais dans un dossier
        qu'il inventerait. Ici tu vois quelle matière va dans quel dossier (déduit des noms) et tu
        peux corriger. Deux dossiers pour une même matière : rien n'est proposé, l'enfant choisit.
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
                  ? 'aucun dossier pour le moment'
                  : `${child.folders.length} dossier${child.folders.length > 1 ? 's' : ''}`}
              </span>
            </summary>
            {child.folders.length === 0 ? (
              <p className="px-3 pb-3 text-xs text-gray-500">
                Aucun sous-dossier n'existe encore pour cet enfant : il ne pourra ranger que dans
                « Autre ». Crée les dossiers (sur le PC ou le NAS) ou attends la synchronisation.
              </p>
            ) : (
              <div className="px-3 pb-3 flex flex-col gap-2">
                {child.subjects.map(s => (
                  <div key={s.name} className="flex flex-wrap items-center gap-1.5">
                    <span className="text-xs text-gray-600 w-40 shrink-0">
                      {s.name}
                      {s.override && <span className="ml-1 text-blue-500" title="Modifié à la main">✎</span>}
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
                      <span className="text-xs text-gray-400 italic">aucun dossier</span>
                    )}
                  </div>
                ))}
                {unmatched > 0 && (
                  <p className="text-xs text-gray-400 mt-1">
                    {unmatched} matière{unmatched > 1 ? 's' : ''} sans dossier : l'enfant choisira
                    lui-même pour ces documents.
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
          ↺ Revenir aux suggestions
        </button>
      )}
    </div>
  )
}

function ClassifySchemaSection() {
  const [status, setStatus] = useState<SchemaStatus | null>(null)
  const [applying, setApplying] = useState(false)

  const reload = useCallback(() => {
    fetchSchemaStatus().then(setStatus).catch(() => setStatus(null))
  }, [])

  useEffect(() => { reload() }, [reload])

  const apply = async () => {
    if (!window.confirm(
      "Mettre à jour la base du module de classement ?\n\n" +
      "Seules des colonnes seront ajoutées — rien n'est supprimé ni modifié."
    )) return
    setApplying(true)
    try {
      const res = await fetch(`${CLASSIFY_API}/admin/schema/upgrade`, { method: 'POST' })
      if (!res.ok) window.alert("La mise à jour a échoué — regarde les logs du module.")
      reload()
    } finally {
      setApplying(false)
    }
  }

  if (status === null || (status.upToDate && status.blocked.length === 0)) return null

  return (
    <div className="bg-white rounded-2xl px-4 py-4 shadow mb-4 flex flex-col gap-3">
      <h3 className="text-sm font-semibold text-gray-700">🗄️ Base du module de classement</h3>
      {status.pending.length > 0 && (
        <>
          <p className="text-xs text-gray-500">
            La base est en retard sur le code : {status.pending.length} colonne
            {status.pending.length > 1 ? 's' : ''} manquante
            {status.pending.length > 1 ? 's' : ''}. Cela arrive après une mise à jour
            qui ajoute un champ.
          </p>
          <ul className="text-xs font-mono text-gray-500 bg-gray-50 rounded-lg p-2">
            {status.pending.map(p => (
              <li key={`${p.table}.${p.column}`}>
                ALTER TABLE {p.table} ADD COLUMN {p.definition}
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
            {applying ? 'Mise à jour…' : 'Mettre à jour la base'}
          </button>
        </>
      )}
      {status.blocked.length > 0 && (
        <div className="text-xs text-red-600">
          <p className="font-semibold">Intervention manuelle nécessaire :</p>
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

  const describe = (r: Reclassified) =>
    r.checked === 0
      ? 'Règles enregistrées.'
      : `Règles enregistrées — ${r.checked} document(s) en attente revu(s), ${r.changed} modifié(s).`

  const apply = async (send: () => Promise<SaveResult>) => {
    setBusy(true)
    setMessage(null)
    const result = await send()
    if (result.ok) {
      setRules(result.rules)
      setMessage({ kind: 'ok', text: describe(result.reclassified) })
      fetchDocuments().then(setDocs).catch(() => undefined)
    } else {
      setMessage({ kind: 'error', text: result.error })
      reload() // show what is really stored, not the edit that was refused
    }
    setBusy(false)
  }

  const save = (next: Rules) => apply(() => sendRules('PUT', toOverrides(next)))

  const applyCourses = async (send: () => Promise<CourseSave>) => {
    setBusy(true)
    setMessage(null)
    const result = await send()
    if (result.ok) {
      setCourses(result.courses)
      const r = result.reclassified
      setMessage({
        kind: 'ok',
        text: r.checked === 0
          ? 'Dossiers enregistrés.'
          : `Dossiers enregistrés — ${r.checked} document(s) en attente revu(s), ${r.changed} modifié(s).`,
      })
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
    const result = await assignChild(docId, childId)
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
    const result = await postDocumentAction(docId, action)
    if (result.ok) {
      setMessage({
        kind: 'ok',
        text: action === 'trash' ? 'Scan supprimé : il est dans la corbeille.' : 'Scan restauré.',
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
      setMessage({ kind: 'ok', text: `${r.checked} document(s) en attente revu(s), ${r.changed} modifié(s).` })
      setDocs(await fetchDocuments())
    } catch {
      setMessage({ kind: 'error', text: 'Le reclassement a échoué.' })
    }
    setBusy(false)
  }

  if (reachable === 'down') {
    return (
      <section className="mb-8">
        <h2 className="text-lg font-semibold text-white mb-3">🗂️ Classement des scans</h2>
        <div className="bg-white rounded-2xl px-4 py-3 shadow text-sm text-gray-500">
          Module injoignable sur <code className="font-mono">{CLASSIFY_API}</code>. C'est normal s'il
          n'est pas déployé ; sinon vérifie le conteneur <code className="font-mono">kids-tada-scanner-classifier</code>
          {' '}(<code className="font-mono">COMPOSE_PROFILES=scan,classify</code>).
        </div>
      </section>
    )
  }

  if (!rules) {
    return (
      <section className="mb-8">
        <h2 className="text-lg font-semibold text-white mb-3">🗂️ Classement des scans</h2>
        <div className="text-sm text-white/50">Chargement…</div>
      </section>
    )
  }

  return (
    <section className="mb-8">
      <h2 className="text-lg font-semibold text-white mb-3">🗂️ Classement des scans</h2>
      <p className="text-xs text-white/50 mb-3">
        Pour chaque scan, le module propose un enfant et une matière ; l'enfant accepte ou corrige
        sur le kiosque. Ici tu règles comment il décide. Les modifications sont enregistrées dans sa
        base et s'appliquent tout de suite aux documents en attente.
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
            applyCourses(() => sendCourses('PUT', toggleFolder(courses, childId, subject, folder)))}
          onReset={() => {
            if (window.confirm('Revenir aux dossiers suggérés pour toutes les matières ?')) {
              applyCourses(() => sendCourses('DELETE'))
            }
          }}
        />
      )}

      <ClassifySchemaSection />

      {rules.customised && (
        <button
          disabled={busy}
          onClick={() => {
            if (window.confirm('Effacer toutes tes modifications et revenir aux règles par défaut ?')) {
              apply(() => sendRules('DELETE'))
            }
          }}
          className="text-xs px-3 py-2 rounded-lg bg-white/10 text-white/70 hover:bg-white/20 font-semibold"
        >
          ↺ Tout réinitialiser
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
