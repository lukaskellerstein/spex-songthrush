import type { ReactNode } from "react";
import { useLanguage, type Key } from "../i18n";

function Home() {
  const { t } = useLanguage();
  return <h1>{t("parent.home.title")}</h1>;
}

// Every page a signed-in parent has. The first is the start page.
export const PARENT_PAGES: { path: string; label: Key; element: ReactNode }[] = [
  { path: "", label: "parent.nav.home", element: <Home /> },
];
