import { Route, Routes } from "react-router";

import { Layout } from "../../components/Layout";
import { FamilyPage } from "./FamilyPage";
import { InvoicePage, InvoicesPage } from "./InvoicesPage";
import { LessonsPage } from "./LessonsPage";
import { RentalsPage } from "./RentalsPage";

export function FamilyArea() {
  return (
    <Layout
      languages
      nav={[
        { to: "/family", label: "nav.home" },
        { to: "/family/lessons", label: "nav.lessons" },
        { to: "/family/invoices", label: "nav.invoices" },
        { to: "/family/instruments", label: "nav.instruments" },
        { to: "/apply", label: "nav.apply" },
      ]}
    >
      <Routes>
        <Route path="lessons" element={<LessonsPage />} />
        <Route path="instruments" element={<RentalsPage />} />
        <Route path="invoices" element={<InvoicesPage />} />
        <Route path="invoices/:invoiceId" element={<InvoicePage />} />
        <Route path="*" element={<FamilyPage />} />
      </Routes>
    </Layout>
  );
}
