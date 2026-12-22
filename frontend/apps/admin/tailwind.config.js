// Admin is read on a phone held in one hand (ADR-0067), so its type scale starts where Tailwind's
// ends for a desktop: "xs" is 14 px, and "sm", the usual text, 16 px. 16 px is also the size
// under which an iPhone zooms the whole page when a field is tapped.
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    fontSize: {
      xs: ['0.875rem', '1.25rem'],
      sm: ['1rem', '1.45rem'],
      base: ['1.0625rem', '1.5rem'],
      lg: ['1.1875rem', '1.6rem'],
      xl: ['1.3125rem', '1.7rem'],
      '2xl': ['1.5625rem', '1.9rem'],
      '3xl': ['1.9375rem', '2.25rem'],
    },
    extend: {},
  },
  plugins: [],
}
