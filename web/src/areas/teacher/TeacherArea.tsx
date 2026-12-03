import { Route, Routes } from "react-router";

import { Layout } from "../../components/Layout";
import { Welcome } from "../../components/Welcome";
import { MyAvailabilityPage } from "../teachers/MyAvailabilityPage";

export function TeacherArea() {
  return (
    <Layout
      nav={[
        { to: "/teacher", label: "nav.home" },
        { to: "/teacher/availability", label: "nav.availability" },
      ]}
    >
      <Routes>
        <Route path="availability" element={<MyAvailabilityPage />} />
        <Route path="*" element={<Welcome title="teacher.title" />} />
      </Routes>
    </Layout>
  );
}
