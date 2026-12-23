// Refuses a text written in a component instead of the translation catalogs (ADR-0051).
//
//   node frontend/scripts/check-texts.mjs        (part of `python scripts/check.py frontend`)
//
// `tsc` already guarantees that French, English and German have the same keys. It cannot see a
// sentence that never reached a catalog: that one stays French whatever the household picks. This
// reads every component of the kiosk and Admin and reports
//
//   - words between tags:                 <p>Aucune tâche</p>
//   - words in a prop a person reads:     title="Retirer", placeholder={`${n} pièces`}
//   - words in a dialog or a message:  ask('Delete?', …), setError('Wrong'), { label: 'New' }
//   - a string with French letters or quotes anywhere else: setError('Échec')
//
// Commands and code (<code>…</code>), names that are the same in every language (NAMES below) and
// thrown errors nobody sees are fine. It also refuses the browser's own pop-ups: confirm(), alert(), prompt()
// (.claude/skills/homemade-popups). For the rare line that is right as it is — a value stored in
// French by a module — end it with `// i18n-ok: why`.

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
// TypeScript 7 has no parser to call from a script; its predecessor does.
import ts from 'typescript-api'

const FRONTEND = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const APPS = ['apps/admin/src', 'apps/screen/src']

// Props whose value ends up in front of a person.
const READ_PROPS = new Set(['title', 'placeholder', 'alt', 'label', 'hint', 'aria-label', 'aria-description', 'buttonLabel', 'ownerLabel'])

// Object fields and calls that carry a text to one of those places.
const READ_FIELDS = new Set(['yes', 'title', 'label', 'text', 'hint', 'placeholder'])
const READ_CALLS = new Set(['ask', 'tell', 'setError', 'setMessage', 'setStatus'])

// The browser's own pop-ups: `ask` and `tell` (Admin's dialog.tsx) instead.
const BROWSER_POPUPS = /^((window|globalThis|self)\.)?(alert|confirm|prompt)$/

// The same in French, English and German.
const NAMES = new Set([
  'kids', 'tada', 'steam', 'google', 'family', 'link', 'microsoft', 'safety', 'giphy', 'pronote', 'schulmanager',
  'onedrive', 'docker', 'qr', 'nas', 'gif', 'gifs', 'ok', 'min', 'h', 's', 'aa', 'id', 'adr',
])

const FRENCH = /[àâçéèêëîïôœùûüÀÂÇÉÈÊËÎÏÔŒÙÛ«»’]/

// Container and column names are not words (`kids-tada-backend`, `no_matching_list`).
// Neither is a shell command.
const words = text => /^(sudo )?docker /.test(text) ? [] : (text.replace(/kids-tada-[\w-]+|\w+_\w+/g, ' ').match(/\p{L}+/gu) ?? []).filter(word => !NAMES.has(word.toLowerCase()))

function* sources(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      if (entry.name !== 'i18n' && entry.name !== 'demo') yield* sources(full)
    } else if (/\.tsx?$/.test(entry.name) && !/\.(d|test)\.tsx?$/.test(entry.name)) {
      yield full
    }
  }
}

function check(file) {
  const text = fs.readFileSync(file, 'utf8')
  const lines = text.split(/\r?\n/)
  const source = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX)
  const found = []
  const popups = []

  const report = (node, value) => {
    const { line } = source.getLineAndCharacterOfPosition(node.getStart(source))
    if (!lines[line].includes('i18n-ok')) found.push({ line: line + 1, text: value.replace(/\s+/g, ' ').trim() })
  }

  const popup = node => {
    const { line } = source.getLineAndCharacterOfPosition(node.getStart(source))
    popups.push(`${line + 1}: ${node.expression.getText(source)}()`)
  }

  // The literal pieces of a string or template, without what is computed inside it.
  const literal = node => {
    if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) return node.text
    if (ts.isTemplateExpression(node)) return [node.head.text, ...node.templateSpans.map(s => s.literal.text)].join(' … ')
    return null
  }

  // Every string an expression can turn into: both sides of `a ? 'x' : 'y'`, `a ?? 'x'`, `a && 'x'`.
  const shown = node => {
    if (ts.isParenthesizedExpression(node)) return shown(node.expression)
    if (ts.isConditionalExpression(node)) return [...shown(node.whenTrue), ...shown(node.whenFalse)]
    if (ts.isBinaryExpression(node)) {
      const operator = node.operatorToken.kind
      if (operator === ts.SyntaxKind.AmpersandAmpersandToken) return shown(node.right)
      const both = [ts.SyntaxKind.BarBarToken, ts.SyntaxKind.QuestionQuestionToken, ts.SyntaxKind.PlusToken]
      return both.includes(operator) ? [...shown(node.left), ...shown(node.right)] : [] // a comparison
    }
    return literal(node) === null ? [] : [node]
  }

  // In a call, a lone lower-case word is a code to translate later: `setError('failed')`.
  const reportShown = (expression, codesAllowed = false) => {
    for (const s of expression ? shown(expression) : []) {
      if (codesAllowed && /^[a-z]+$/.test(literal(s))) continue
      if (words(literal(s)).length > 0) report(s, literal(s))
    }
  }

  const visit = node => {
    if (ts.isImportDeclaration(node) || ts.isThrowStatement(node)) return
    // <code> holds a command, a path or a container name; <style> holds CSS; an SVG <text> is a logo's letter.
    if (ts.isJsxElement(node) && ['code', 'style', 'text'].includes(node.openingElement.tagName.getText(source))) return

    if (ts.isJsxText(node)) {
      if (words(node.text).length > 0) report(node, node.text)
      return
    }
    // <p>{open ? 'Masquer' : 'Afficher'}</p>
    if (ts.isJsxExpression(node) && node.expression && !ts.isJsxAttribute(node.parent)) {
      reportShown(node.expression)
    }
    if (ts.isJsxAttribute(node) && node.initializer && READ_PROPS.has(node.name.getText(source))) {
      reportShown(ts.isJsxExpression(node.initializer) ? node.initializer.expression : node.initializer)
    }
    if (ts.isPropertyAssignment(node) && READ_FIELDS.has(node.name.getText(source))) reportShown(node.initializer)
    if (ts.isCallExpression(node) && READ_CALLS.has(node.expression.getText(source))) {
      node.arguments.forEach(argument => reportShown(argument, true))
    }
    if (ts.isCallExpression(node) && BROWSER_POPUPS.test(node.expression.getText(source))) popup(node)
    const value = literal(node)
    if (value !== null && FRENCH.test(value)) report(node, value)

    ts.forEachChild(node, visit)
  }
  visit(source)

  // One text can match two rules; say it once.
  const seen = new Set()
  return { popups, texts: found.filter(f => !seen.has(`${f.line}|${f.text}`) && seen.add(`${f.line}|${f.text}`)) }
}

let count = 0
let popupCount = 0
for (const app of APPS) {
  for (const file of sources(path.join(FRONTEND, app))) {
    const name = path.relative(FRONTEND, file).replaceAll('\\', '/')
    const { popups, texts } = check(file)
    for (const { line, text } of texts) {
      count += 1
      console.error(`${name}:${line}: ${text}`)
    }
    for (const popup of popups) {
      popupCount += 1
      console.error(`${name}:${popup}`)
    }
  }
}
if (count > 0) {
  console.error(`\n${count} text(s) outside the catalogs: move them to src/i18n/{fr,en,de}.ts and use t('…').`)
  console.error('How: .claude/skills/translated-texts/SKILL.md')
}
if (popupCount > 0) {
  console.error(`\n${popupCount} pop-up(s) of the browser: use Kids-TaDa's own.`)
  console.error('How: .claude/skills/homemade-popups/SKILL.md')
}
if (count + popupCount > 0) process.exit(1)
console.log("Every text is in the translation catalogs, and no pop-up is the browser's.")
