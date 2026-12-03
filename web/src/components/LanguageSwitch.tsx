import { useI18n } from "../i18n";

export function LanguageSwitch() {
  const { language, setLanguage, t } = useI18n();
  return (
    <div className="languages" role="group" aria-label={t("language.label")}>
      {(["cs", "en"] as const).map((code) => (
        <button key={code} type="button" lang={code} aria-pressed={language === code} onClick={() => setLanguage(code)}>
          {code === "cs" ? "Česky" : "English"}
        </button>
      ))}
    </div>
  );
}
