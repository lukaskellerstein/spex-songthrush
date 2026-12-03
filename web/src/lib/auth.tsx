import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, ApiError, setSignedOutHandler } from './api'
import type { Me, Role } from './types'

interface AuthValue {
  /** undefined while we do not know yet. */
  me: Me | null | undefined
  failed: boolean
  setMe: (me: Me | null) => void
  signOut: () => Promise<void>
  retry: () => void
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null | undefined>(undefined)
  const [failed, setFailed] = useState(false)

  const load = useCallback(() => {
    setFailed(false)
    api.get<Me>('identity/me').then(setMe, (error) => {
      if (error instanceof ApiError && error.status === 401) setMe(null)
      else setFailed(true)
    })
  }, [])

  useEffect(() => {
    setSignedOutHandler(() => setMe(null))
    load()
  }, [load])

  const signOut = useCallback(async () => {
    await api.post('identity/auth/logout').catch(() => {})
    setMe(null)
  }, [])

  return (
    <AuthContext.Provider value={{ me, failed, setMe, signOut, retry: load }}>{children}</AuthContext.Provider>
  )
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error('AuthProvider is missing')
  return value
}

export const homeOf = (role: Role) => (role === 'parent' ? '/portal' : role === 'teacher' ? '/teacher' : '/office')
