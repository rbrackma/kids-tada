// Fails when the kiosk built for old tablets isn't plain ES5 (ADR-0057).
//
// iOS 9 stops at the first piece of newer syntax and shows a black screen, and nothing in the
// build says so: a bundler update did exactly that (ADR-0072). Run after the kiosk's build:
//
//   node scripts/check-old-tablets.mjs      (part of `python scripts/check.py frontend`)

import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { parse } from 'acorn'

const ASSETS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../apps/screen/dist/assets')
const files = fs.existsSync(ASSETS) ? fs.readdirSync(ASSETS).filter((f) => /-legacy-.*\.js$/.test(f)) : []
let failed = false

if (files.length < 2) {
  console.error(`Expected the app and its polyfills for old tablets in ${ASSETS}, found ${files.length} file(s).`)
  failed = true
}
for (const file of files) {
  const code = fs.readFileSync(path.join(ASSETS, file), 'utf8')
  try {
    parse(code, { ecmaVersion: 5 })
  } catch (error) {
    console.error(`${file} is not ES5: ${error.message}\n  …${code.slice(Math.max(0, error.pos - 60), error.pos + 60)}…`)
    failed = true
  }
}
if (failed) process.exit(1)
console.log('The kiosk for old tablets is plain ES5.')
