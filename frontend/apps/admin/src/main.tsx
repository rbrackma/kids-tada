import React from 'react'
import ReactDOM from 'react-dom/client'
import './index.css'
import App from './App'
import { watchForCode } from './lock'

const show = () => {
  watchForCode()
  ReactDOM.createRoot(document.getElementById('root')!).render(
    <React.StrictMode>
      <App />
    </React.StrictMode>
  )
}

// The demo on the project's site: no backend, a recorded family. Not part of the real Admin.
if (import.meta.env.MODE === 'demo') void import('./demo').then(d => d.startDemo()).then(show)
else show()
