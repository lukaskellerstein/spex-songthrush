import { Route, Routes } from "react-router";

import { Layout } from "../../components/Layout";
import { Welcome } from "../../components/Welcome";
import { AccountsPage } from "../accounts/AccountsPage";
import { RatesPage } from "../billing/RatesPage";
import { CoursesPage } from "../courses/CoursesPage";

export function DirectorArea() {
  return (
    <Layout
      nav={[
        { to: "/director", label: "nav.home" },
        { to: "/director/courses", label: "nav.courses" },
        { to: "/director/rates", label: "nav.rates" },
        { to: "/director/accounts", label: "nav.accounts" },
        { to: "/office", label: "nav.office" },
      ]}
    >
      <Routes>
        <Route path="courses" element={<CoursesPage />} />
        <Route path="rates" element={<RatesPage />} />
        <Route path="accounts" element={<AccountsPage />} />
        <Route path="*" element={<Welcome title="director.title" />} />
      </Routes>
    </Layout>
  );
}
