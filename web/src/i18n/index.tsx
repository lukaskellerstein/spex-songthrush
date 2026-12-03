/**
 * cs/en. Parent and public screens follow the switch (else the family's language);
 * staff areas are wrapped in <CzechOnly>.
 */
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { useSession } from "../auth/session";
import { cs, type MessageKey } from "./cs";
import { en } from "./en";

export type Language = "cs" | "en";
export type { MessageKey };
export const dictionaries: Record<Language, Record<MessageKey, string>> = { cs, en };
const STORAGE_KEY = "st_language";

export function translate(language: Language, key: MessageKey, params: Record<string, unknown> = {}): string {
  return dictionaries[language][key].replace(/\{(\w+)\}/g, (match, name) =>
    name in params ? String(params[name]) : match,
  );
}

interface I18n {
  language: Language;
  setLanguage: (language: Language) => void;
  t: (key: MessageKey, params?: Record<string, unknown>) => string;
}

const Context = createContext<I18n | null>(null);

function stored(): Language | null {
  const value = localStorage.getItem(STORAGE_KEY);
  return value === "cs" || value === "en" ? value : null;
}

function value(language: Language, setLanguage: I18n["setLanguage"]): I18n {
  return { language, setLanguage, t: (key, params) => translate(language, key, params) };
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const { user } = useSession();
  const [chosen, setChosen] = useState<Language | null>(stored);
  const staff = user != null && user.role !== "parent";
  const language: Language = staff ? "cs" : (chosen ?? user?.language ?? "cs");

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  const i18n = useMemo(
    () =>
      value(language, (next) => {
        localStorage.setItem(STORAGE_KEY, next);
        setChosen(next);
      }),
    [language],
  );
  return <Context.Provider value={i18n}>{children}</Context.Provider>;
}

export function CzechOnly({ children }: { children: ReactNode }) {
  const i18n = useMemo(() => value("cs", () => {}), []);
  useEffect(() => {
    document.documentElement.lang = "cs";
  }, []);
  return <Context.Provider value={i18n}>{children}</Context.Provider>;
}

export function useI18n(): I18n {
  const context = useContext(Context);
  if (!context) throw new Error("useI18n outside LanguageProvider");
  return context;
}
