import React, { useEffect, useRef, useState } from 'react'
import { useT } from './i18n'

// Derived from the page's own origin, not hardcoded — same convention as App.tsx.
const API = `${window.location.protocol}//${window.location.hostname}:8000`

type GifEntry = { id: number; child_id: string; title: string; keyword: string; url: string }

// Keyed by child — each child only ever sees their own approved GIFs
// (GET /children/{id}/gifs), so a single shared cache would leak between them.
const manifestCache = new Map<string, GifEntry[]>()

async function loadManifest(childId: string): Promise<GifEntry[]> {
  const cached = manifestCache.get(childId)
  if (cached) return cached
  try {
    const res = await fetch(`${API}/children/${childId}/gifs`)
    const data: GifEntry[] = await res.json()
    manifestCache.set(childId, data)
    return data
  } catch {
    return []
  }
}

function pickRandom<T>(arr: T[]): T | null {
  if (!arr.length) return null
  return arr[Math.floor(Math.random() * arr.length)]
}

type Props = {
  childId: string
  visible: boolean
  onDone: () => void
  durationMs?: number
}

export default function Celebration({ childId, visible, onDone, durationMs = 3000 }: Props) {
  const [gif, setGif] = useState<GifEntry | null>(null)
  const t = useT()

  // ChildPanel passes an inline `onDone` (`() => setCelebrating(false)`), a fresh
  // function identity on every one of its re-renders — e.g. when the coin-balance
  // response for this same completion arrives after the network await. Reading
  // both through refs, updated on every render but NOT in the effect's dependency
  // array, keeps the effect keyed only to `visible` actually flipping — otherwise
  // that unrelated re-render would tear down and restart this effect mid-celebration,
  // picking a second random GIF while the first was still playing.
  const onDoneRef = useRef(onDone)
  const durationMsRef = useRef(durationMs)
  onDoneRef.current = onDone
  durationMsRef.current = durationMs

  useEffect(() => {
    if (!visible) return
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    loadManifest(childId).then(manifest => {
      if (cancelled) return
      const picked = pickRandom(manifest)
      setGif(picked)
      timer = setTimeout(() => onDoneRef.current(), durationMsRef.current)
    })
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [visible, childId])

  if (!visible) return null

  return (
    <div
      className="absolute inset-0 z-50 flex flex-col items-center justify-center bg-black/60 rounded-none"
      onClick={onDone}
    >
      <div className="text-5xl mb-4 animate-bounce">🎉</div>

      {gif ? (
        <img
          src={`${API}${gif.url}`}
          alt={gif.title}
          className="max-h-64 max-w-xs rounded-2xl shadow-2xl"
        />
      ) : (
        /* fallback until the daily download + Admin review has approved at least one GIF */
        <div className="text-6xl">⭐️</div>
      )}

      <p className="mt-4 text-white text-2xl font-bold drop-shadow">{t('kiosk.celebration.bravo')}</p>
      <p className="text-white/60 text-sm mt-1">{t('kiosk.celebration.tapToContinue')}</p>
    </div>
  )
}
