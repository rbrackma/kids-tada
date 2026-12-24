import React from 'react'
import ReactDOM from 'react-dom/client'
import './index.css'
import App from './App'
import { installCookie } from './lock'

installCookie()

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
)
