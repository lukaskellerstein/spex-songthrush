import { useEffect, useRef, useState, type ReactNode } from "react";
import { NavLink, useLocation } from "react-router";

import { ApiError } from "../api/client";
import { useSession } from "../auth/session";
import { useI18n, type MessageKey } from "../i18n";
import { ErrorMessage } from "./ErrorMessage";
import { LanguageSwitch } from "./LanguageSwitch";

export interface NavItem {
  to: string;
  label: MessageKey;
}

/** Links under one heading of the menu. */
export interface NavGroup {
  label: MessageKey;
  items: NavItem[];
}

export type NavEntry = NavItem | NavGroup;

/**
 * A menu too long for a row of links: headings that open one at a time, and on a narrow
 * screen (see styles.css) all of it behind a "Menu" button.
 */
function GroupedNav({ nav }: { nav: NavEntry[] }) {
  const { t } = useI18n();
  const { pathname } = useLocation();
  const [menu, setMenu] = useState(false);
  const [group, setGroup] = useState<MessageKey | null>(null);
  const ref = useRef<HTMLElement>(null);
  const close = () => {
    setMenu(false);
    setGroup(null);
  };
  const open = menu || group !== null;
  // Also when the page changes without a click in the menu, such as by "back".
  useEffect(close, [pathname]);
  useEffect(() => {
    if (!open) return;
    const outside = (event: Event) => {
      if (!ref.current!.contains(event.target as Node)) close();
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      // Back to the button that opened it, so the keyboard does not lose its place.
      ref.current!.querySelector<HTMLElement>('[aria-expanded="true"]')?.focus();
      close();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  const link = (item: NavItem) => (
    <NavLink key={item.to} to={item.to} end onClick={close}>
      {t(item.label)}
    </NavLink>
  );
  return (
    <nav ref={ref} className={menu ? "grouped open" : "grouped"}>
      <button
        type="button"
        className="menu-toggle"
        aria-expanded={menu}
        aria-controls="menu"
        onClick={() => (menu ? close() : setMenu(true))}
      >
        {t("nav.menu")}
      </button>
      <div id="menu" className="menu">
        {nav.map((entry) => {
          if (!("items" in entry)) return link(entry);
          const current = entry.items.some((item) => pathname === item.to || pathname.startsWith(`${item.to}/`));
          const shown = group === entry.label;
          return (
            <div key={entry.label} className="group">
              <button
                type="button"
                className={current ? "current" : undefined}
                aria-current={current ? "true" : undefined}
                aria-expanded={shown}
                aria-controls={entry.label}
                onClick={() => setGroup(shown ? null : entry.label)}
              >
                {t(entry.label)}
              </button>
              <ul id={entry.label} aria-label={t(entry.label)} hidden={!shown}>
                {entry.items.map((item) => (
                  <li key={item.to}>{link(item)}</li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
    </nav>
  );
}

export function Layout({
  nav = [],
  languages = false,
  children,
}: {
  nav?: NavEntry[];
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
        {nav.some((entry) => "items" in entry) ? (
          <GroupedNav nav={nav} />
        ) : (
          <nav>
            {(nav as NavItem[]).map((item) => (
              <NavLink key={item.to} to={item.to} end>
                {t(item.label)}
              </NavLink>
            ))}
          </nav>
        )}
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
