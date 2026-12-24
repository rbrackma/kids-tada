import { OWN_SCREEN } from './ownScreen'

// The backend, behind the address this page came from: the web server passes /api on to it
// (frontend/api.nginx.conf; vite.config.ts while developing). No other port is needed.
// A child's own screen asks under its own name, and gets only that child's data (ADR-0079).
export const API = OWN_SCREEN === null ? '/api' : `/api/for/${encodeURIComponent(OWN_SCREEN.replace(/\//g, '~'))}`
