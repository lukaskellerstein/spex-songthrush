import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'

export interface Loaded<T> {
  data: T | undefined
  error: unknown
  reload: () => void
}

/** GET a path; `null` means "nothing to load yet". Old data stays while the same path reloads. */
export function useGet<T>(path: string | null): Loaded<T> {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: unknown }>({ path: null })
  const [version, setVersion] = useState(0)
  const latest = useRef(0)

  useEffect(() => {
    if (path === null) return
    const ticket = ++latest.current
    api.get<T>(path).then(
      (data) => ticket === latest.current && setState({ path, data }),
      (error) => ticket === latest.current && setState({ path, error }),
    )
  }, [path, version])

  const reload = useCallback(() => setVersion((v) => v + 1), [])
  const current = state.path === path
  return { data: current ? state.data : undefined, error: current ? state.error : undefined, reload }
}
