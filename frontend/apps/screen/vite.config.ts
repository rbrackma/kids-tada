import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import legacy from '@vitejs/plugin-legacy'
import type { Plugin } from 'vite'
import qrcode from 'qrcode-generator'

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

export default defineConfig(({ mode }) => ({
  plugins: [
    react(),
    requirementsQr(),
    legacy({
      targets: OLD_DEVICES,
      // The modern bundle is lowered to the plugin's default modern targets (Safari /
      // iOS 12+, so no `??` or `?.` left in it), and an inline check sends anything
      // older (iOS 9–11) to the legacy bundle.
      modernPolyfills: true,
      // fetch arrived in iOS 10.3; core-js covers the language, not web APIs.
      additionalLegacyPolyfills: ['whatwg-fetch'],
    }),
  ],
  build: { cssTarget: ['safari9', 'chrome49'], ...(mode === 'demo' ? { outDir: 'dist-demo' } : {}) },
  ...(mode === 'demo' ? { base: demoBase() } : {}),
  server: { port: 12345 },
}))
