import { createContext, useContext, useState, type ReactNode } from "react";
import cs from "./locales/cs.json";
import en from "./locales/en.json";

export type Language = "cs" | "en";
export type Key = keyof typeof cs;

const texts: Record<Language, Partial<Record<Key, string>>> = { cs, en };

// Staff screens are always Czech. Parent screens use the chosen language.
export function translate(language: Language, key: Key): string {
  const staffKey = key.startsWith("staff.");
  return texts[staffKey ? "cs" : language][key] ?? cs[key];
}

const LanguageContext = createContext<{ language: Language; setLanguage: (l: Language) => void }>({
  language: "cs",
  setLanguage: () => {},
});

function stored(): Language {
  return window.localStorage?.getItem("language") === "en" ? "en" : "cs";
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, set] = useState<Language>(stored);
  const setLanguage = (next: Language) => {
    window.localStorage?.setItem("language", next);
    set(next);
  };
  return <LanguageContext.Provider value={{ language, setLanguage }}>{children}</LanguageContext.Provider>;
}

export function useLanguage() {
  const context = useContext(LanguageContext);
  return { ...context, t: (key: Key) => translate(context.language, key) };
}

export function LanguageSwitch() {
  const { language, setLanguage, t } = useLanguage();
  return (
    <label>
      {t("common.language")}{" "}
      <select value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
        <option value="cs">Čeština</option>
        <option value="en">English</option>
      </select>
    </label>
  );
}
