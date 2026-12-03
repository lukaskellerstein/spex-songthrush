import { Route, Routes } from "react-router";

import { useSession } from "../../auth/session";
import { Layout, type NavItem } from "../../components/Layout";
import { Welcome } from "../../components/Welcome";
import { AccountsPage } from "../accounts/AccountsPage";

export function OfficeArea() {
  const { user } = useSession();
  const nav: NavItem[] = [
    { to: "/office", label: "nav.home" },
    { to: "/office/accounts", label: "nav.accounts" },
  ];
  // The director may do everything the office may, and needs the way back.
  if (user?.role === "director") nav.push({ to: "/director", label: "nav.director" });
  return (
    <Layout nav={nav}>
      <Routes>
        <Route path="accounts" element={<AccountsPage />} />
        <Route path="*" element={<Welcome title="office.title" />} />
      </Routes>
    </Layout>
  );
}
