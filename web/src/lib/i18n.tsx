import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

export type Lang = 'cs' | 'en'

interface LangValue {
  lang: Lang
  setLang: (lang: Lang) => void
  /** Everything a parent can see has both texts side by side. */
  t: (cs: string, en: string) => string
}

const KEY = 'songthrush.lang'

function stored(): Lang {
  try {
    return localStorage.getItem(KEY) === 'en' ? 'en' : 'cs'
  } catch {
    return 'cs'
  }
}

const make = (lang: Lang, setLang: (lang: Lang) => void): LangValue => ({
  lang,
  setLang,
  t: (cs, en) => (lang === 'cs' ? cs : en),
})

const LangContext = createContext<LangValue>(make('cs', () => {}))

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, set] = useState<Lang>(stored)
  const setLang = useCallback((next: Lang) => {
    set(next)
    try {
      localStorage.setItem(KEY, next)
    } catch {
      /* private mode: the choice lasts until the page is closed */
    }
  }, [])
  useEffect(() => {
    document.documentElement.lang = lang
  }, [lang])
  const value = useMemo(() => make(lang, setLang), [lang, setLang])
  return <LangContext.Provider value={value}>{children}</LangContext.Provider>
}

/** The screens of teachers and the office are in Czech only. */
export function CzechOnly({ children }: { children: ReactNode }) {
  const value = useMemo(() => make('cs', () => {}), [])
  return (
    <LangContext.Provider value={value}>
      <div lang="cs">{children}</div>
    </LangContext.Provider>
  )
}

export const useLang = () => useContext(LangContext)
