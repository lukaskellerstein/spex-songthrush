import { useEffect, useState } from "react";
import { Link, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { api, type Account } from "../api";
import { LanguageSwitch, useLanguage } from "../i18n";
import { Form } from "../ui";
import { PARENT_PAGES, PUBLIC_PAGES } from "./pages";

function SignIn() {
  const { t } = useLanguage();
  return (
    <>
      <h1>{t("parent.welcome.title")}</h1>
      <p>{t("parent.welcome.text")}</p>
      <p>
        {PUBLIC_PAGES.map((page) => (
          <Link key={page.path} to={`/parent/${page.path}`}>
            {t(page.label)}{" "}
          </Link>
        ))}
      </p>
      <h2>{t("parent.signin.title")}</h2>
      <Form
        fields={[{ name: "email", label: t("parent.signin.email"), type: "email" }]}
        submit={t("parent.signin.send")}
        onSubmit={(values) => api("POST", "identity/parent/link", values)}
      />
      <p>{t("parent.signin.sent")}</p>
      <Link to="/">{t("parent.welcome.staffLink")}</Link>
    </>
  );
}

// The token comes after "#". It is used only by this POST, so a mail scanner cannot spend it.
function Enter({ onSignedIn }: { onSignedIn: (account: Account) => void }) {
  const { t } = useLanguage();
  const { hash } = useLocation();
  const navigate = useNavigate();
  const [failed, setFailed] = useState(false);

  async function enter() {
    try {
      onSignedIn(await api<Account>("POST", "identity/parent/enter", { token: hash.slice(1) }));
      navigate("/parent", { replace: true });
    } catch {
      setFailed(true);
    }
  }

  return failed ? (
    <>
      <p role="alert">{t("parent.signin.bad")}</p>
      <Link to="/parent">{t("parent.signin.title")}</Link>
    </>
  ) : (
    <button onClick={enter}>{t("parent.signin.enter")}</button>
  );
}

export function ParentArea() {
  const { t, language, setLanguage } = useLanguage();
  const [account, setAccount] = useState<Account | null>(null);

  useEffect(() => {
    api<Account>("GET", "identity/me").then(
      (me) => {
        if (me.role !== "parent") return;
        setAccount(me);
        if (!window.localStorage?.getItem("language") && me.language) setLanguage(me.language);
      },
      () => {},
    );
    // Only once, when the area opens.
  }, []);

  const signOut = () => api("POST", "identity/logout").then(() => setAccount(null));

  return (
    <main lang={language}>
      <header>
        {account && (
          <nav>
            {PARENT_PAGES.map((page) => (
              <Link key={page.path} to={`/parent/${page.path}`}>
                {t(page.label)}
              </Link>
            ))}
            <button onClick={signOut}>{t("parent.logout")}</button>
          </nav>
        )}
        <Link to="/parent/privacy">{t("parent.privacy.title")}</Link>
        <LanguageSwitch />
      </header>
      <Routes>
        <Route path="enter" element={<Enter onSignedIn={setAccount} />} />
        {PUBLIC_PAGES.map((page) => (
          <Route key={page.path} path={page.path} element={page.element} />
        ))}
        {account ? (
          PARENT_PAGES.map((page) => <Route key={page.path} path={page.path} element={page.element} />)
        ) : (
          <Route index element={<SignIn />} />
        )}
        <Route path="*" element={<Navigate to="/parent" replace />} />
      </Routes>
    </main>
  );
}
