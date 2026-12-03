// Parents choose Czech or English. Staff screens are always Czech.
// A key that is missing in one language fails the type check.
import { createContext, useContext } from 'react'
import { ApiError } from '../api'
import cs from './cs.json'
import en from './en.json'

export type Language = 'cs' | 'en'
export type Key = keyof typeof cs

const texts: Record<Language, Record<Key, string>> = { cs, en }
const STORED = 'songthrush.language'

export const LanguageContext = createContext<Language>('cs')

export function useT() {
  const language = useContext(LanguageContext)
  return (key: Key) => texts[language][key]
}

export function useLanguage() {
  return useContext(LanguageContext)
}

export function errorKey(error: unknown): Key {
  const key = error instanceof ApiError ? `error.${error.code}` : ''
  return key in cs ? (key as Key) : 'error.other'
}

export function storedLanguage(): Language {
  // A sign-in link says which language the parent used.
  const asked = new URLSearchParams(window.location.search).get('lang')
  const value = asked ?? window.localStorage.getItem(STORED)
  return value === 'en' ? 'en' : 'cs'
}

export function storeLanguage(language: Language) {
  window.localStorage.setItem(STORED, language)
}
