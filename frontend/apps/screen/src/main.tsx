import React from 'react'
import ReactDOM from 'react-dom/client'
import './index.css'
import App from './App'
import AskPage from './AskPage'
import KioskErrorBoundary from './KioskErrorBoundary'

// `vite build --mode demo` (ADR-0058): the public demo, with a made-up household answered in
// the browser instead of a backend. Replaced at build time, so the kiosk's own build has none
// of it.
const DEMO = import.meta.env.MODE === 'demo'

// A parent's phone, after the QR code of « Ask an AI » (ADR-0050). Not URLSearchParams: old wall
// tablets run this line too, and iOS 9 has none.
const ask = /[?&]ask=([a-z-]+)/.exec(window.location.search)

// Lets a hard refresh keep working while the LAN/NAS is unreachable — without
// this, that navigation request has nothing to fall back to and the browser
// shows its own offline error before any of this app's own code ever runs.
// See public/sw.js. Not in the demo: there is nothing to be offline from.
if (!DEMO && !ask && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {})
  })
}

function render(banner?: React.ReactNode) {
  const app = (
    <KioskErrorBoundary>
      {ask ? <AskPage topic={ask[1]} /> : <App />}
    </KioskErrorBoundary>
  )
  ReactDOM.createRoot(document.getElementById('root')!).render(
    <React.StrictMode>
      {banner ? (
        <div className="flex flex-col h-full">
          {banner}
          <div className="flex-1 min-h-0">{app}</div>
        </div>
      ) : app}
    </React.StrictMode>
  )
}

if (DEMO) {
  Promise.all([import('./demo/fakeBackend'), import('./demo/DemoSiteBanner')]).then(([backend, { default: Banner }]) => {
    backend.installDemoBackend()
    render(ask ? undefined : <Banner />)
  })
} else {
  render()
}
