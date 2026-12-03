import { Route, Routes } from "react-router";

import { Layout } from "../../components/Layout";
import { Welcome } from "../../components/Welcome";

export function FamilyArea() {
  return (
    <Layout languages nav={[{ to: "/family", label: "nav.home" }]}>
      <Routes>
        <Route path="*" element={<Welcome title="family.title" empty />} />
      </Routes>
    </Layout>
  );
}
