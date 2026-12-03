import { Route, Routes } from "react-router";

import { Layout } from "../../components/Layout";
import { FamilyPage } from "./FamilyPage";
import { LessonsPage } from "./LessonsPage";

export function FamilyArea() {
  return (
    <Layout
      languages
      nav={[
        { to: "/family", label: "nav.home" },
        { to: "/family/lessons", label: "nav.lessons" },
        { to: "/apply", label: "nav.apply" },
      ]}
    >
      <Routes>
        <Route path="lessons" element={<LessonsPage />} />
        <Route path="*" element={<FamilyPage />} />
      </Routes>
    </Layout>
  );
}
