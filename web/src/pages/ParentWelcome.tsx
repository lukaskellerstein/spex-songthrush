import { Link } from "react-router-dom";
import { LanguageSwitch, useLanguage } from "../i18n";

export function ParentWelcome() {
  const { t, language } = useLanguage();
  return (
    <main lang={language}>
      <LanguageSwitch />
      <h1>{t("parent.welcome.title")}</h1>
      <p>{t("parent.welcome.text")}</p>
      <Link to="/">{t("parent.welcome.staffLink")}</Link>
    </main>
  );
}
