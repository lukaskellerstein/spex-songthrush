// Load one address, and run changes that load it again.
import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import { errorKey, type Key } from './i18n'

export function useData<T>(path: string) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState<Key>()
  const [notice, setNotice] = useState<Key>()

  const load = useCallback(() => api<T>(path), [path])

  useEffect(() => {
    let current = true
    load().then(
      (next) => current && setData(next),
      (failure) => current && setError(errorKey(failure)),
    )
    return () => {
      current = false
    }
  }, [load])

  async function run(action: () => Promise<unknown>, done: Key = 'saved') {
    setError(undefined)
    setNotice(undefined)
    try {
      await action()
      setData(await load())
      setNotice(done)
      return true
    } catch (failure) {
      setError(errorKey(failure))
      return false
    }
  }

  return { data, error, notice, run }
}

export type Run = ReturnType<typeof useData>['run']
