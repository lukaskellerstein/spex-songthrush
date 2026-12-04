import { Route, Routes } from "react-router";

import { Layout } from "../../components/Layout";
import { Welcome } from "../../components/Welcome";
import { PasswordPage } from "../accounts/PasswordPage";
import { ProgramPage } from "../concerts/ProgramPage";
import { MakeupTimesPage } from "../lessons/MakeupTimesPage";
import { StudentsPage } from "../lessons/StudentsPage";
import { TimetablePage } from "../lessons/TimetablePage";
import { MyAvailabilityPage } from "../teachers/MyAvailabilityPage";
import { TermDatesPage } from "./TermDatesPage";

export function TeacherArea() {
  return (
    <Layout
      nav={[
        { to: "/teacher", label: "nav.home" },
        { to: "/teacher/timetable", label: "nav.timetable" },
        { to: "/teacher/students", label: "nav.students" },
        { to: "/teacher/concerts", label: "nav.concerts" },
        { to: "/teacher/times", label: "nav.makeupTimes" },
        { to: "/teacher/availability", label: "nav.availability" },
        { to: "/teacher/year", label: "nav.year" },
        { to: "/teacher/password", label: "nav.password" },
      ]}
    >
      <Routes>
        <Route path="timetable" element={<TimetablePage role="teacher" />} />
        <Route path="students" element={<StudentsPage />} />
        <Route path="concerts" element={<ProgramPage role="teacher" />} />
        <Route path="times" element={<MakeupTimesPage />} />
        <Route path="availability" element={<MyAvailabilityPage />} />
        <Route path="year" element={<TermDatesPage />} />
        <Route path="password" element={<PasswordPage />} />
        <Route path="*" element={<Welcome title="teacher.title" />} />
      </Routes>
    </Layout>
  );
}
