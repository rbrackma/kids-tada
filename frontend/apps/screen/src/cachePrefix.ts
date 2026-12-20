// Where the kiosk's offline cache lives in localStorage (ADR-0021). The public demo
// (ADR-0058) uses its own prefix, so running it on the same origin as a dev kiosk can never
// leave sample data in that kiosk's cache, and neither's error boundary clears the other's.
export const CACHE_PREFIX = import.meta.env.MODE === 'demo' ? 'kiosk_demo_cache_' : 'kiosk_cache_'
