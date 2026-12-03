import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { useGet } from "../api/hooks";
import { ErrorText, Table, type Column } from "./ui";

export type LessonStudent = { contacts?: { name: string; email: string; phone: string }[]; participant_id: string; student_id: string; name: string; mark: string | null; note: string; excused: boolean };
export type Lesson = {
  id: string; kind: string; state: string; day: string; start: string; starts_at: string; minutes: number;
  course_cs: string; course_en: string; teacher_id: string; teacher: string; room_id: string; room: string; building: string;
  group_id: string | null; students: LessonStudent[]; started: boolean; short_notice: boolean;
};

export function iso(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function addDays(day: string, days: number): string {
  const date = new Date(`${day}T12:00:00`);
  date.setDate(date.getDate() + days);
  return iso(date);
}

function thisMonday(): string {
  const today = new Date();
  return addDays(iso(today), -((today.getDay() + 6) % 7));
}

/** The warning text for a change that would take lessons away, or null if it takes none. */
export async function affected(path: string, body: unknown, heading: string): Promise<string | null> {
  const lessons = await api<{ day: string; start: string; teacher: string; students: { name: string }[] }[]>("school", path, { body });
  if (lessons.length === 0) return null;
  const lines = lessons.slice(0, 20).map((l) => `${l.day} ${l.start} ${l.teacher}: ${l.students.map((s) => s.name).join(", ")}`);
  return `${heading} (${lessons.length})\n${lines.join("\n")}`;
}

export function useWeek() {
  const [monday, setMonday] = useState(thisMonday);
  const lessons = useGet<Lesson[]>("school", `/lessons?first=${monday}&last=${addDays(monday, 6)}`);
  return { monday, setMonday, lessons };
}

export function WeekPicker({ monday, setMonday }: { monday: string; setMonday: (day: string) => void }) {
  const { t } = useTranslation();
  return (
    <p className="row">
      <button type="button" className="secondary" onClick={() => setMonday(addDays(monday, -7))}>{t("timetable.previousWeek")}</button>
      <input type="date" aria-label={t("timetable.week")} value={monday} onChange={(e) => {
        if (!e.target.value) return;
        const date = new Date(`${e.target.value}T12:00:00`);
        setMonday(addDays(e.target.value, -((date.getDay() + 6) % 7)));
      }} />
      <button type="button" className="secondary" onClick={() => setMonday(addDays(monday, 7))}>{t("timetable.nextWeek")}</button>
    </p>
  );
}

export function LessonTable({ rows, error, extra = [] }: { rows: Lesson[] | undefined; error?: unknown; extra?: Column<Lesson>[] }) {
  const { t, i18n } = useTranslation();
  const weekday = (day: string) => new Date(`${day}T12:00:00`).toLocaleDateString(i18n.language, { weekday: "short", day: "numeric", month: "numeric" });
  const notes = (l: Lesson): ReactNode => l.students.map((s) => (
    <div key={s.participant_id}>
      {s.name}
      {s.mark && <small> · {t(`marks.${s.mark}`)}</small>}
      {s.note && <small> · {s.note}</small>}
    </div>
  ));
  return (
    <>
      <Table rows={rows} columns={[
        [t("setup.day"), (l) => weekday(l.day)],
        [t("setup.from"), (l) => l.start.slice(0, 5)],
        [t("setup.course"), (l) => (i18n.language === "en" ? l.course_en : l.course_cs)],
        [t("accounts.teacher"), (l) => l.teacher],
        [t("timetable.room"), (l) => `${l.room}, ${l.building}`],
        [t("families.students"), notes],
        [t("timetable.state"), (l) => t(`lessonStates.${l.state}`)],
        ...extra,
      ]} />
      <ErrorText error={error} />
    </>
  );
}
