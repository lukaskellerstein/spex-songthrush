import { Route, Routes } from "react-router";

import { useSession } from "../../auth/session";
import { Layout, type NavEntry } from "../../components/Layout";
import { Welcome } from "../../components/Welcome";
import { AccountsPage } from "../accounts/AccountsPage";
import { PasswordPage } from "../accounts/PasswordPage";
import { BankPage } from "../billing/BankPage";
import { InstrumentsPage } from "../billing/InstrumentsPage";
import { InvoicesPage, OfficeInvoicePage } from "../billing/InvoicesPage";
import { MoneyBackPage } from "../billing/MoneyBackPage";
import { PayPage } from "../billing/PayPage";
import { RatesPage } from "../billing/RatesPage";
import { UnpaidPage } from "../billing/UnpaidPage";
import { BuildingsPage } from "../buildings/BuildingsPage";
import { ConcertsPage } from "../concerts/ConcertsPage";
import { CoursesPage } from "../courses/CoursesPage";
import { ApplicationsPage } from "../joining/ApplicationsPage";
import { FamiliesPage } from "../joining/FamiliesPage";
import { FamilyDetailPage } from "../joining/FamilyDetailPage";
import { GroupsPage } from "../joining/GroupsPage";
import { WaitingPage } from "../joining/WaitingPage";
import { CancellationsPage } from "../lessons/CancellationsPage";
import { ReenrolmentPage } from "../lessons/ReenrolmentPage";
import { TimetablePage } from "../lessons/TimetablePage";
import { ToMovePage } from "../lessons/ToMovePage";
import { BulkEmailPage } from "../messages/BulkEmailPage";
import { SentLogPage } from "../messages/SentLogPage";
import { NumbersPage } from "../numbers/NumbersPage";
import { TeachersPage } from "../teachers/TeachersPage";
import { YearPage } from "../year/YearPage";

export function OfficeArea() {
  const { user } = useSession();
  const nav: NavEntry[] = [
    { to: "/office", label: "nav.home" },
    {
      label: "navGroup.teaching",
      items: [
        { to: "/office/timetable", label: "nav.timetable" },
        { to: "/office/cancellations", label: "nav.cancellations" },
        { to: "/office/to-move", label: "nav.toMove" },
        { to: "/office/reenrolment", label: "nav.reenrolment" },
        { to: "/office/concerts", label: "nav.concerts" },
      ],
    },
    {
      label: "navGroup.people",
      items: [
        { to: "/office/applications", label: "nav.applications" },
        { to: "/office/waiting", label: "nav.waiting" },
        { to: "/office/groups", label: "nav.groups" },
        { to: "/office/families", label: "nav.families" },
      ],
    },
    {
      label: "navGroup.messages",
      items: [
        { to: "/office/messages", label: "nav.messages" },
        { to: "/office/sent", label: "nav.sent" },
      ],
    },
    {
      label: "navGroup.money",
      items: [
        { to: "/office/invoices", label: "nav.invoices" },
        { to: "/office/bank", label: "nav.bank" },
        { to: "/office/unpaid", label: "nav.unpaid" },
        { to: "/office/money-back", label: "nav.moneyBack" },
        { to: "/office/instruments", label: "nav.instruments" },
        { to: "/office/pay", label: "nav.pay" },
        { to: "/office/rates", label: "nav.rates" },
      ],
    },
    {
      label: "navGroup.settings",
      items: [
        { to: "/office/year", label: "nav.year" },
        { to: "/office/buildings", label: "nav.buildings" },
        { to: "/office/courses", label: "nav.courses" },
        { to: "/office/teachers", label: "nav.teachers" },
        { to: "/office/accounts", label: "nav.accounts" },
      ],
    },
    { to: "/office/numbers", label: "nav.numbers" },
    { to: "/office/password", label: "nav.password" },
  ];
  // The director may do everything the office may, and needs the way back.
  if (user?.role === "director") nav.push({ to: "/director", label: "nav.director" });
  return (
    <Layout nav={nav}>
      <Routes>
        <Route path="numbers" element={<NumbersPage />} />
        <Route path="concerts" element={<ConcertsPage />} />
        <Route path="timetable" element={<TimetablePage role="office" />} />
        <Route path="cancellations" element={<CancellationsPage />} />
        <Route path="to-move" element={<ToMovePage />} />
        <Route path="reenrolment" element={<ReenrolmentPage />} />
        <Route path="applications" element={<ApplicationsPage />} />
        <Route path="waiting" element={<WaitingPage />} />
        <Route path="groups" element={<GroupsPage />} />
        <Route path="families" element={<FamiliesPage />} />
        <Route path="families/:familyId" element={<FamilyDetailPage />} />
        <Route path="messages" element={<BulkEmailPage />} />
        <Route path="sent" element={<SentLogPage />} />
        <Route path="invoices" element={<InvoicesPage />} />
        <Route path="invoices/:invoiceId" element={<OfficeInvoicePage />} />
        <Route path="bank" element={<BankPage />} />
        <Route path="unpaid" element={<UnpaidPage />} />
        <Route path="money-back" element={<MoneyBackPage />} />
        <Route path="instruments" element={<InstrumentsPage />} />
        <Route path="pay" element={<PayPage />} />
        <Route path="rates" element={<RatesPage />} />
        <Route path="year" element={<YearPage />} />
        <Route path="buildings" element={<BuildingsPage />} />
        <Route path="courses" element={<CoursesPage />} />
        <Route path="teachers" element={<TeachersPage />} />
        <Route path="accounts" element={<AccountsPage />} />
        <Route path="password" element={<PasswordPage />} />
        <Route path="*" element={<Welcome title="office.title" />} />
      </Routes>
    </Layout>
  );
}
