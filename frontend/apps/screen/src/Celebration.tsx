import React, { useEffect, useState } from 'react'

type GifEntry = { id: string; file: string; title: string; duration_ms?: number }

let cachedManifest: GifEntry[] | null = null

async function loadManifest(): Promise<GifEntry[]> {
  if (cachedManifest) return cachedManifest
  try {
    const res = await fetch('/gifs/manifest.json')
    cachedManifest = await res.json()
    return cachedManifest ?? []
  } catch {
    return []
  }
}

function pickRandom<T>(arr: T[]): T | null {
  if (!arr.length) return null
  return arr[Math.floor(Math.random() * arr.length)]
}

type Props = {
  visible: boolean
  onDone: () => void
  durationMs?: number
}

export default function Celebration({ visible, onDone, durationMs = 3000 }: Props) {
  const [gif, setGif] = useState<GifEntry | null>(null)

  useEffect(() => {
    if (!visible) return
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    loadManifest().then(manifest => {
      if (cancelled) return
      const picked = pickRandom(manifest)
      setGif(picked)
      // One loop through the GIF, never more than durationMs — a short GIF
      // looping 2-3 times inside a flat window reads as chaotic.
      const effective = Math.min(picked?.duration_ms ?? durationMs, durationMs)
      timer = setTimeout(onDone, effective)
    })
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [visible, durationMs, onDone])

  if (!visible) return null

  return (
    <div
      className="absolute inset-0 z-50 flex flex-col items-center justify-center bg-black/60 rounded-none"
      onClick={onDone}
    >
      <div className="text-5xl mb-4 animate-bounce">🎉</div>

      {gif ? (
        <img
          src={`/gifs/${gif.file}`}
          alt={gif.title}
          className="max-h-64 max-w-xs rounded-2xl shadow-2xl"
        />
      ) : (
        /* fallback when manifest is empty — run scripts/download-gifs.py first */
        <div className="text-6xl">⭐️</div>
      )}

      <p className="mt-4 text-white text-2xl font-bold drop-shadow">Bravo !</p>
      <p className="text-white/60 text-sm mt-1">Appuie pour continuer</p>
    </div>
  )
}
