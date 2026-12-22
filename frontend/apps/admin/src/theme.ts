// One colour per main tab (ADR-0065). Switching tab changes the accent of the whole page — the
// line under the top bar, the glow behind the page, the active tab and tile — so a parent can tell at a glance where they are, on a phone as on a desktop.
//
// Colours are "R G B" triplets so Tailwind can use them with an opacity:
// `bg-[rgb(var(--accent)/0.2)]`. The canvas is a deep navy, not black: the existing cards are
// white with dark text and the headings white, so the page stays dark enough for both.

export type Theme = { accent: string; ink: string }

// `ink` is the text colour on a solid accent background (dark on the light accents).
export const THEMES = {
  today: { accent: '56 189 248', ink: '#082f49' }, // sky — the day
  family: { accent: '245 158 11', ink: '#1f1300' }, // amber — coins, rewards, the household
  homework: { accent: '139 92 246', ink: '#ffffff' }, // violet — school
  documents: { accent: '16 185 129', ink: '#022c22' }, // emerald — scans and the children's files
  system: { accent: '148 163 184', ink: '#0f172a' }, // slate — the machinery
} as const satisfies Record<string, Theme>

export const CANVAS = '#121a2e'

export function themeStyle(theme: Theme): React.CSSProperties {
  return {
    ['--accent' as string]: theme.accent,
    ['--accent-ink' as string]: theme.ink,
    background: `radial-gradient(1100px 420px at 50% -140px, rgb(${theme.accent} / 0.38), transparent 70%), ${CANVAS}`,
  }
}
