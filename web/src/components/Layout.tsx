import { useState, type ReactNode } from "react";
import { NavLink } from "react-router";

import { ApiError } from "../api/client";
import { useSession } from "../auth/session";
import { useI18n, type MessageKey } from "../i18n";
import { ErrorMessage } from "./ErrorMessage";
import { LanguageSwitch } from "./LanguageSwitch";

export interface NavItem {
  to: string;
  label: MessageKey;
}

export function Layout({
  nav = [],
  languages = false,
  children,
}: {
  nav?: NavItem[];
  languages?: boolean;
  children: ReactNode;
}) {
  const { user, signOut } = useSession();
  const { t } = useI18n();
  const [error, setError] = useState<ApiError | null>(null);
  return (
    <>
      <header>
        <strong>{t("app.name")}</strong>
        <nav>
          {nav.map((item) => (
            <NavLink key={item.to} to={item.to} end>
              {t(item.label)}
            </NavLink>
          ))}
        </nav>
        <div className="right">
          {languages && <LanguageSwitch />}
          {user && (
            <>
              <span>{user.name}</span>
              <button type="button" onClick={() => signOut().catch((e: ApiError) => setError(e))}>
                {t("nav.signout")}
              </button>
            </>
          )}
        </div>
      </header>
      <main className="page">
        <ErrorMessage error={error} />
        {children}
      </main>
    </>
  );
}
