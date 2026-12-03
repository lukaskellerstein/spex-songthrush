import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import cs from "./cs.json";
import en from "./en.json";

const stored = localStorage.getItem("language");

void i18n.use(initReactI18next).init({
  resources: { cs: { translation: cs }, en: { translation: en } },
  lng: stored ?? (navigator.language.startsWith("cs") ? "cs" : "en"),
  fallbackLng: "cs",
  interpolation: { escapeValue: false },
});

export function setLanguage(language: "cs" | "en") {
  localStorage.setItem("language", language);
  document.documentElement.lang = language;
  void i18n.changeLanguage(language);
}

export default i18n;
