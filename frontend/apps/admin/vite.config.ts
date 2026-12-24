import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// `vite build --mode demo`: Admin with a made-up family, for the project's site (site/build.py).
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  // Older than Vite's default (Safari 16.4, Chrome 111), so a phone of 2020 still opens Admin.
  build: { target: ['es2020', 'safari14', 'chrome87', 'firefox78'], ...(mode === 'demo' ? { outDir: 'dist-demo' } : {}) },
  ...(mode === 'demo' ? { base: './' } : {}),
  // In the image, nginx does this: frontend/api.nginx.conf.
  server: { port: 9999, proxy: { '/api': { target: 'http://localhost:8000', rewrite: p => p.slice('/api'.length), headers: { 'X-Kids-TaDa-Page': 'admin' } } } },
}))
