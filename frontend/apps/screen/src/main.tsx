import React from 'react'
import ReactDOM from 'react-dom/client'
import './index.css'
import App from './App'
import KioskErrorBoundary from './KioskErrorBoundary'

// Lets a hard refresh keep working while the LAN/NAS is unreachable — without
// this, that navigation request has nothing to fall back to and the browser
// shows its own offline error before any of this app's own code ever runs.
// See public/sw.js.
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {})
  })
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <KioskErrorBoundary>
      <App />
    </KioskErrorBoundary>
  </React.StrictMode>
)
