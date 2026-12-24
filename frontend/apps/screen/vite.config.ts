import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import legacy from '@vitejs/plugin-legacy'
import type { Plugin } from 'vite'
import qrcode from 'qrcode-generator'
import { transformSync } from '@babel/core'
import { createReadStream, statSync } from 'node:fs'
import path from 'node:path'

// Old tablets make good wall screens, but Vite's default build only runs on Safari 14+:
// on an older iPad the script fails to parse and the kiosk stays black. plugin-legacy adds
// a second, ES5 + polyfills bundle that only browsers without ES-module support load
// (<script nomodule>), plus polyfills for modern browsers that miss newer built-ins.
// Recent browsers keep loading the modern bundle, unchanged.
const OLD_DEVICES = ['defaults', 'iOS >= 9', 'Safari >= 9', 'Chrome >= 49', 'Android >= 5']

// `vite build --mode demo`: the public demo on GitHub Pages (ADR-0058), written to dist-demo/.
// Served under /kids-tada/ (https://rbrackma.github.io/kids-tada/), or under DEMO_BASE when set:
// `/` for a custom domain, which Pages serves at the root. Every other mode is the kiosk, unchanged.
function demoBase(): string {
  const raw = (process.env.DEMO_BASE ?? '').trim() || '/kids-tada/'
  return `/${raw.replace(/^\/+|\/+$/g, '')}/`.replace(/^\/\/$/, '/')
}

// The "screen too old" banner in index.html (ADR-0062) points to the software requirements
// with a QR code. Drawn here at build time as an inline SVG, so the old browser that shows it
// needs no script library.
const REQUIREMENTS_URL =
  'https://github.com/rbrackma/kids-tada/blob/main/hardware/README.md#software-requirements-which-devices-can-show-the-kiosk'

function requirementsQr(): Plugin {
  return {
    name: 'requirements-qr',
    transformIndexHtml(html) {
      const qr = qrcode(0, 'M')
      qr.addData(REQUIREMENTS_URL)
      qr.make()
      // Not scalable on purpose: old Safari sizes a viewBox-only inline SVG unreliably.
      const svg = qr.createSvgTag({ cellSize: 3, margin: 2 })
      return html
        .replace('__REQUIREMENTS_QR__', svg.replace(/'/g, '"').replace(/\n/g, ''))
        .replace('__REQUIREMENTS_URL__', REQUIREMENTS_URL)
    },
  }
}

// The bundler wraps the old tablets' polyfills in arrow functions, the oldest syntax it can
// write (ES2015), and iOS 9 stops at the first one. Babel turns that file into ES5.
function es5Polyfills(): Plugin {
  return {
    name: 'es5-polyfills',
    enforce: 'post',
    generateBundle(_, bundle) {
      for (const file of Object.values(bundle)) {
        if (file.type !== 'chunk' || !file.fileName.includes('polyfills-legacy')) continue
        const result = transformSync(file.code, {
          babelrc: false,
          configFile: false,
          compact: true,
          sourceType: 'script',
          // typeof-symbol would rewrite the very code that defines Symbol.
          presets: [['@babel/preset-env', { targets: { ie: '9' }, exclude: ['transform-typeof-symbol'] }]],
        })
        if (!result?.code) this.error('the polyfills for old tablets could not be converted to ES5')
        file.code = result.code
      }
    },
  }
}

// The doc-as-code pages of ❓ Help (ADR-0050), while developing. In the image, nginx serves them.
const DOC_TYPES: Record<string, string> = { '.html': 'text/html; charset=utf-8', '.json': 'application/json' }

function docPages(): Plugin {
  return {
    name: 'doc-pages',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const url = (req.url ?? '').split('?')[0].replace(/\/$/, '/index.html')
        if (!/^\/doc-as-code-(architecture|specifications|database)\/[\w./-]+$/.test(url) || url.includes('..')) return next()
        const file = path.join(server.config.root, '../../..', url)
        if (!statSync(file, { throwIfNoEntry: false })?.isFile()) { res.statusCode = 404; res.end(); return }
        res.setHeader('Content-Type', DOC_TYPES[path.extname(file)] ?? 'text/plain; charset=utf-8')
        createReadStream(file).pipe(res)
      })
    },
  }
}

export default defineConfig(({ mode }) => ({
  plugins: [
    react(),
    requirementsQr(),
    legacy({
      targets: OLD_DEVICES,
      // Browsers of 2022 and later (Safari / iOS 16.4) use the modern bundle; an inline check
      // sends anything older to the legacy bundle.
      modernPolyfills: true,
      // fetch arrived in iOS 10.3; core-js covers the language, not web APIs.
      additionalLegacyPolyfills: ['whatwg-fetch'],
    }),
    es5Polyfills(),
    docPages(),
  ],
  // terser, not Vite's default (oxc): oxc rewrites the old-tablet bundle with template literals,
  // which iOS 9 can't read. scripts/check-old-tablets.mjs fails when that bundle isn't ES5.
  build: { minify: 'terser', ...(mode === 'demo' ? { outDir: 'dist-demo' } : {}) },
  ...(mode === 'demo' ? { base: demoBase() } : {}),
  // In the image, nginx does this: frontend/api.nginx.conf.
  server: { port: 12345, proxy: { '/api': { target: 'http://localhost:8000', rewrite: p => p.slice('/api'.length), headers: { 'X-Kids-TaDa-Page': 'kiosk' } } } },
}))
