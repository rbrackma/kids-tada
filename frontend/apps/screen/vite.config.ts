import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import legacy from '@vitejs/plugin-legacy'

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
export default defineConfig(({ mode }) => ({
  plugins: [
    react(),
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
