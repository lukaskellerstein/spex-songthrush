import { useEffect, useState } from "react";
import { Link, Navigate, Route, Routes } from "react-router-dom";
import { api, type Account, type Role } from "./api";
import { useLanguage, type Key } from "./i18n";
import { Accounts } from "./pages/Accounts";
import { Login } from "./pages/Login";
import { ParentWelcome } from "./pages/ParentWelcome";

// What each role sees in the menu.
const MENU: { path: string; label: Key; roles: Role[] }[] = [
  { path: "/", label: "staff.nav.home", roles: ["director", "office", "teacher"] },
  { path: "/accounts", label: "staff.nav.accounts", roles: ["director", "office"] },
];

function Staff() {
  const { t } = useLanguage();
  const [account, setAccount] = useState<Account | null | undefined>(undefined);

  useEffect(() => {
    api<Account>("GET", "identity/me").then(setAccount, () => setAccount(null));
  }, []);

  if (account === undefined) return null;
  if (account === null || account.role === "parent") return <Login onSignedIn={setAccount} />;

  const menu = MENU.filter((item) => item.roles.includes(account.role));
  const signOut = () => api("POST", "identity/logout").then(() => setAccount(null));

  return (
    <div lang="cs">
      <header>
        <nav>
          {menu.map((item) => (
            <Link key={item.path} to={item.path}>
              {t(item.label)}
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
          {menu.some((item) => item.path === "/accounts") && (
            <Route path="/accounts" element={<Accounts me={account} />} />
          )}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}

export function App() {
  return (
    <Routes>
      <Route path="/parent" element={<ParentWelcome />} />
      <Route path="*" element={<Staff />} />
    </Routes>
  );
}
