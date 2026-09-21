// Which of the school's subject colours a scanned document's folder should wear (ADR-0041).
//
// The colours belong to the school's system: every homework item, lesson and grade the kiosk
// already shows carries one next to its subject's name. The scanning module knows nothing of
// them — it only says which subject a folder holds ("Allemand" for `deutsch-plank`). This is
// the one place the two are joined, and it is joined *here*, in the screen, so that either
// module can be switched off or removed without the other noticing: with no homework there is
// simply no palette and every folder stays neutral.

export type SubjectColour = { subject: string; color: string }

// Accents, capitals and punctuation never decide a match: "HISTOIRE-GEOGRAPHIE" is
// "histoire geographie", and so is the classifier's "Histoire-Géographie".
function plain(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
}

// What a school system may call a subject that the classifier names differently. Each entry
// is a *start* of a label, so "anglais" already covers "ANGLAIS LV1" without being listed.
const ALIASES: Record<string, string[]> = {
  mathematiques: ['maths', 'math'],
  'histoire geographie': ['hist geo', 'histoire geo'],
  svt: ['sciences de la vie', 'sciences vie'],
  'physique chimie': ['physique'],
  technologie: ['techno'],
  eps: ['ed physique', 'education physique'],
  musique: ['education musicale', 'ed musicale'],
  emc: ['enseign moral', 'enseignement moral'],
  'arts plastiques': ['art plastique'],
}

// Only a plain CSS hex colour is applied. Anything else is treated as "no colour" rather than
// handed to a style attribute.
const HEX = /^#[0-9a-f]{3,8}$/i

/** The school's colour for `subject`, or null when it has none — the caller then stays neutral. */
export function colourForSubject(subject: string | null, palette: SubjectColour[]): string | null {
  if (!subject) return null
  const key = plain(subject)
  if (!key) return null
  const names = [key, ...(ALIASES[key] ?? [])]
  for (const entry of palette) {
    const label = plain(entry.subject)
    if (!label) continue
    const matches =
      names.some(name => label === name || label.startsWith(`${name} `)) ||
      key.startsWith(`${label} `)
    if (matches) return HEX.test(entry.color) ? entry.color : null
  }
  return null
}
