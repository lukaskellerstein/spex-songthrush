import { Route, Routes } from "react-router";

import { Layout } from "../../components/Layout";
import { FamilyPage } from "./FamilyPage";

export function FamilyArea() {
  return (
    <Layout
      languages
      nav={[
        { to: "/family", label: "nav.home" },
        { to: "/apply", label: "nav.apply" },
      ]}
    >
      <Routes>
        <Route path="*" element={<FamilyPage />} />
      </Routes>
    </Layout>
  );
}
