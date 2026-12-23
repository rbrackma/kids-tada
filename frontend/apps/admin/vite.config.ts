import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  // Older than Vite's default (Safari 16.4, Chrome 111), so a phone of 2020 still opens Admin.
  build: { target: ['es2020', 'safari14', 'chrome87', 'firefox78'] },
  server: { port: 9999 },
})
