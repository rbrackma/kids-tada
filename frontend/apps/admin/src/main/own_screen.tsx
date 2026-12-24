import { useMemo, useRef, useState } from 'react'
import { qrPath } from '@kids-tada/ui'
import { RowFold } from '../ui'
import { useT } from '../i18n'

// The address of a child's own screen (ADR-0079), for their tablet: to scan, to copy or to type.

// The public demo has no kiosk behind it: an example of an address at home.
const KIOSK = import.meta.env.MODE === 'demo' ? 'http://nas:12345/' : `${window.location.protocol}//${window.location.hostname}:12345/`

export function OwnScreen({ name, address, other }: {
  name: string; address: string
  other?: string // another child's address, for the example with two
}) {
  const t = useT()
  const url = KIOSK + address
  const qr = useMemo(() => qrPath(url), [url])
  const field = useRef<HTMLInputElement>(null)
  const [copied, setCopied] = useState(false)
  // At home the page is plain http, where the browser has no navigator.clipboard.
  const copy = () => {
    field.current?.focus()
    field.current?.setSelectionRange(0, url.length)
    try { setCopied(document.execCommand('copy')) } catch { /* the address is selected: copied by hand */ }
  }
  return (
    <RowFold title={<span className="text-base font-bold">📱 {t('children.own')}</span>} summary={<span className="break-all">/{address}</span>}>
      <div className="flex flex-col gap-3 text-sm text-gray-800">
        <p>{t('children.ownText', { name })}</p>
        <div className="flex flex-wrap gap-2">
          <input ref={field} readOnly value={url} aria-label={t('children.own')} className="field flex-1 min-w-[14rem]" onFocus={e => e.target.select()} />
          <button type="button" className="btn btn-soft" onClick={copy}>{copied ? `✓ ${t('children.copied')}` : t('children.copy')}</button>
        </div>
        {qr && (
          <svg width={180} height={180} viewBox={`0 0 ${qr.n} ${qr.n}`} shapeRendering="crispEdges" role="img" aria-label={t('children.qr', { name })} className="self-center">
            <rect width={qr.n} height={qr.n} fill="#fff" />
            <path d={qr.d} fill="#000" />
          </svg>
        )}
        {other && <p>{t('children.ownTwo', { example: `/${address}-${other}` })}</p>}
        <p className="text-gray-600">{t('children.ownLimit')}</p>
      </div>
    </RowFold>
  )
}
