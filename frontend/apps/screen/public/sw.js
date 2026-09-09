// Minimal offline-resilience shell cache for the kiosk screen.
//
// Network-first for same-origin GET requests (the app shell: index.html, the
// built JS/CSS bundle), falling back to whatever was last cached when the
// network is unreachable — so a hard refresh while the LAN/NAS is down still
// shows the kiosk's last-loaded page instead of the browser's own offline
// error. Deliberately leaves cross-origin requests (the backend API on :8000)
// untouched — those get their own staleness handling in the app itself (see
// App.tsx's localStorage-based cache), since API data needs a "how stale is
// this" timestamp, not a raw HTTP response cache.
const CACHE_NAME = 'kiosk-shell-v1'

self.addEventListener('install', () => {
  self.skipWaiting()
})

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  )
})

self.addEventListener('fetch', event => {
  const { request } = event
  if (request.method !== 'GET') return
  if (new URL(request.url).origin !== self.location.origin) return

  event.respondWith(
    fetch(request)
      .then(response => {
        const copy = response.clone()
        caches.open(CACHE_NAME).then(cache => cache.put(request, copy)).catch(() => {})
        return response
      })
      .catch(() => caches.match(request).then(cached => {
        if (cached) return cached
        // Only a failed *navigation* falls back to the shell — an uncached
        // JS/CSS chunk (e.g. right after a new deploy the kiosk never got to
        // fetch before going offline) must fail cleanly instead of resolving
        // with HTML content, which would throw a syntax error where a script
        // or stylesheet was expected.
        if (request.mode === 'navigate') return caches.match('/index.html')
        return Response.error()
      }))
  )
})
