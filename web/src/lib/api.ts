export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string | null = null,
    readonly params: Record<string, unknown> = {},
    /** The fields pydantic refused (422). */
    readonly fields: string[] = [],
  ) {
    super(code ?? `HTTP ${status}`)
  }
}

let onSignedOut: () => void = () => {}
export const setSignedOutHandler = (handler: () => void) => {
  onSignedOut = handler
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, credentials: 'same-origin' }
  if (body instanceof FormData) init.body = body
  else if (body !== undefined) {
    init.body = JSON.stringify(body)
    init.headers = { 'Content-Type': 'application/json' }
  }
  let response: Response
  try {
    response = await fetch(`/api/${path}`, init)
  } catch {
    throw new ApiError(0)
  }
  const data: unknown = await response.json().catch(() => null)
  if (response.ok) {
    if (data === null) throw new ApiError(502)
    return data as T
  }
  const detail = (data as { detail?: unknown } | null)?.detail
  if (Array.isArray(detail)) {
    const fields = detail.flatMap((d: { loc?: unknown[] }) => (d.loc ?? []).map(String))
    throw new ApiError(response.status, null, {}, fields)
  }
  const { code, params } = (detail ?? {}) as { code?: string; params?: Record<string, unknown> }
  if (code === 'not_signed_in') onSignedOut()
  throw new ApiError(response.status, code ?? null, params ?? {})
}

export const api = {
  get: <T>(path: string) => request<T>('GET', path),
  post: <T = unknown>(path: string, body?: unknown) => request<T>('POST', path, body),
  put: <T = unknown>(path: string, body?: unknown) => request<T>('PUT', path, body),
  patch: <T = unknown>(path: string, body?: unknown) => request<T>('PATCH', path, body),
  delete: <T = unknown>(path: string) => request<T>('DELETE', path),
}

export const query = (params: Record<string, string | undefined | null>) => {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) if (value) search.set(key, value)
  const text = search.toString()
  return text ? `?${text}` : ''
}
