import { API } from './shared'
import type { T } from './i18n'
import { fr } from './i18n/fr'

// Requests whose failure a parent reads. The server names what went wrong with a code, in a header
// (backend/app/core/error_codes.py, ADR-0051); here it becomes a sentence in the household's language.

const CODE_HEADER = 'X-Error-Code'

export class HttpError extends Error {
  constructor(readonly status: number, readonly code: string | null, readonly detail: string | null) {
    super(detail ?? `HTTP ${status}`)
  }
}

export async function httpError(res: Response): Promise<HttpError> {
  const detail = await res.json().then(d => d?.detail).catch(() => null)
  return new HttpError(res.status, res.headers.get(CODE_HEADER), typeof detail === 'string' ? detail : null)
}

export async function call<R>(path: string, method = 'GET', body?: unknown): Promise<R> {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) throw await httpError(res)
  return res.status === 204 ? (undefined as R) : res.json()
}

type Code = keyof typeof fr.failure.code
const isCode = (code: string | null): code is Code => code !== null && Object.prototype.hasOwnProperty.call(fr.failure.code, code)

function byStatus(status: number): keyof typeof fr.failure.status {
  if (status === 404 || status === 410) return 'gone'
  if (status === 409) return 'changed'
  if (status === 400 || status === 422) return 'value'
  if (status === 502 || status === 503 || status === 504) return 'service'
  return 'server'
}

/** Why a request failed. Without a code this screen knows, a general sentence, then the server's own words. */
export function errorText(error: unknown, t: T): string {
  if (!(error instanceof HttpError)) return t('failure.silent')
  // The web server's own words: the backend itself didn't answer.
  if ((error.status === 502 || error.status === 504) && !error.code && !error.detail) return t('failure.silent')
  if (isCode(error.code)) return t(`failure.code.${error.code}`)
  return `${t(`failure.status.${byStatus(error.status)}`)} (${error.detail ?? error.status})`
}
