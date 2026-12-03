import { Route, Routes } from "react-router";

import { useSession } from "../../auth/session";
import { Layout, type NavItem } from "../../components/Layout";
import { Welcome } from "../../components/Welcome";
import { AccountsPage } from "../accounts/AccountsPage";
import { BuildingsPage } from "../buildings/BuildingsPage";
import { CoursesPage } from "../courses/CoursesPage";
import { TeachersPage } from "../teachers/TeachersPage";
import { YearPage } from "../year/YearPage";

export function OfficeArea() {
  const { user } = useSession();
  const nav: NavItem[] = [
    { to: "/office", label: "nav.home" },
    { to: "/office/year", label: "nav.year" },
    { to: "/office/buildings", label: "nav.buildings" },
    { to: "/office/courses", label: "nav.courses" },
    { to: "/office/teachers", label: "nav.teachers" },
    { to: "/office/accounts", label: "nav.accounts" },
  ];
  // The director may do everything the office may, and needs the way back.
  if (user?.role === "director") nav.push({ to: "/director", label: "nav.director" });
  return (
    <Layout nav={nav}>
      <Routes>
        <Route path="year" element={<YearPage />} />
        <Route path="buildings" element={<BuildingsPage />} />
        <Route path="courses" element={<CoursesPage />} />
        <Route path="teachers" element={<TeachersPage />} />
        <Route path="accounts" element={<AccountsPage />} />
        <Route path="*" element={<Welcome title="office.title" />} />
      </Routes>
    </Layout>
  );
}
