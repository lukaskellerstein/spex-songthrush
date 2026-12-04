import { useEffect, useState } from "react";
import { Link, Navigate, Route, Routes } from "react-router-dom";
import { api, type Account } from "./api";
import { useLanguage, type Key } from "./i18n";
import { STAFF_PAGES } from "./staff/pages";
import { Login } from "./pages/Login";
import { ParentArea } from "./parent/ParentArea";

function Staff() {
  const { t } = useLanguage();
  const [account, setAccount] = useState<Account | null | undefined>(undefined);

  useEffect(() => {
    api<Account>("GET", "identity/me").then(setAccount, () => setAccount(null));
  }, []);

  if (account === undefined) return null;
  if (account === null || account.role === "parent") return <Login onSignedIn={setAccount} />;

  const menu = STAFF_PAGES.filter((page) => page.roles.includes(account.role));
  const signOut = () => api("POST", "identity/logout").then(() => setAccount(null));

  return (
    <div lang="cs">
      <header>
        <nav>
          <Link to="/">{t("staff.nav.home")}</Link>
          {menu.map((item) => (
            <Link key={item.path} to={item.path}>
              {item.label}
            </Link>
          ))}
        </nav>
        <span>
          {account.name} ({t(`staff.role.${account.role}` as Key)})
        </span>
        <button onClick={signOut}>{t("staff.logout")}</button>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<h1>{t("staff.home.title")}</h1>} />
          {menu.map((page) => (
            <Route key={page.path} path={page.path} element={page.element(account)} />
          ))}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}

export function App() {
  return (
    <Routes>
      <Route path="/parent/*" element={<ParentArea />} />
      <Route path="*" element={<Staff />} />
    </Routes>
  );
}
