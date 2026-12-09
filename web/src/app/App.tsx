import { useEffect, type ReactElement } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, Route, Routes } from "react-router";
import { api } from "../api/client";
import { useGet } from "../api/hooks";
import { setLanguage } from "../i18n";
import { Home } from "../features/office/home/Home";
import { pages } from "./pages";
import { LinkLanding, SignIn } from "../features/auth/SignIn";

export type Role = "parent" | "teacher" | "office" | "director";
export type Me = { id: string; name: string; email: string; role: Role; language: "cs" | "en"; family_id: string | null; teacher_id: string | null };
export type Page = { path: string; label: string; roles: Role[]; element: (me: Me) => ReactElement };

function LanguageSwitch({ me }: { me?: Me }) {
  const { i18n } = useTranslation();
  const other = i18n.language === "cs" ? "en" : "cs";
  const change = () => {
    setLanguage(other);
    if (me) void api("identity", "/me", { method: "PATCH", body: { language: other } });
  };
  return <button type="button" className="link" onClick={change}>{other === "en" ? "English" : "Čeština"}</button>;
}

export function App() {
  const { t } = useTranslation();
  const session = useGet<Me>("identity", "/me");
  const me = session.data;
  useEffect(() => {
    // Staff work in Czech; parents choose.
    if (me) setLanguage(me.role === "parent" ? me.language : "cs");
  }, [me?.role, me?.language]);
  const allowed = pages.filter((p) => me && p.roles.includes(me.role));
  const signOut = async () => {
    await api("identity", "/sign-out", { method: "POST" });
    window.location.assign("/");
  };
  return (
    <>
      <header>
        <strong>Songthrush</strong>
        <nav>
          {allowed.map((p) => <NavLink key={p.path} to={p.path} end>{t(p.label)}</NavLink>)}
          {!me && <NavLink to="/apply">{t("nav.apply")}</NavLink>}
          {(!me || me.role === "parent") && <NavLink to="/summer">{t("nav.summer")}</NavLink>}
        </nav>
        <span className="spacer" />
        {(!me || me.role === "parent") && <LanguageSwitch me={me} />}
        {me && <button type="button" className="link" onClick={signOut}>{t("signIn.signOut")}</button>}
      </header>
      <main>
        <Routes>
          <Route path="/sign-in/link" element={<LinkLanding />} />
          {pages.filter((p) => p.roles.length === 0).map((p) => <Route key={p.path} path={p.path} element={p.element(me as Me)} />)}
          {allowed.map((p) => <Route key={p.path} path={p.path} element={p.element(me!)} />)}
          <Route path="*" element={!session.isFetched ? <p>{t("common.loading")}</p> : me ? (me.role === "office" || me.role === "director" ? <Home name={me.name} /> : <p>{t("common.welcome", { name: me.name })}</p>) : <SignIn />} />
        </Routes>
      </main>
    </>
  );
}
