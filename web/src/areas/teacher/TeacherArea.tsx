import { Route, Routes } from "react-router";

import { Layout } from "../../components/Layout";
import { Welcome } from "../../components/Welcome";

export function TeacherArea() {
  return (
    <Layout nav={[{ to: "/teacher", label: "nav.home" }]}>
      <Routes>
        <Route path="*" element={<Welcome title="teacher.title" />} />
      </Routes>
    </Layout>
  );
}
