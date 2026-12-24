import qrcode from 'qrcode-generator'

// Turns a link into something a phone can open: one square module = one cell of the viewBox, plus
// a 4-module quiet zone (the margin the QR spec asks for, or scanners struggle).
// The URL goes through `new URL().href` first so it is plain ASCII (percent-encoded path,
// punycode host): the library's default byte encoding would mangle "é" in a Wikipédia link.
// null: far too long for a QR code, nothing sensible to show.
export function qrPath(url: string): { d: string; n: number } | null {
  let data = url
  try { data = new URL(url).href } catch { /* keep as typed */ }
  try {
    const qr = qrcode(0, 'M')
    qr.addData(data)
    qr.make()
    const n = qr.getModuleCount()
    let d = ''
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        if (qr.isDark(r, c)) d += `M${c + 4} ${r + 4}h1v1h-1z`
      }
    }
    return { d, n: n + 8 }
  } catch {
    return null
  }
}
