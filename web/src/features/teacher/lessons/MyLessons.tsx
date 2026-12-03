import { useState } from "react";
import { useTranslation } from "react-i18next";
import { LessonTable, useWeek, WeekPicker, type Lesson } from "../../../components/lessons";
import { Section } from "../../../components/ui";
import { Marking } from "../marking/Marking";

/** Parents of the students taught in the week shown. */
function Contacts({ lessons }: { lessons: Lesson[] }) {
  const { t } = useTranslation();
  const students = [...new Map(lessons.flatMap((l) => l.students).map((s) => [s.student_id, s])).values()];
  if (!students.length) return null;
  return (
    <Section title={t("lessons.contacts")}>
      <ul>
        {students.map((s) => (
          <li key={s.student_id}>
            <strong>{s.name}</strong>
            {s.contacts?.map((c) => (
              <div key={c.email}>
                {c.name}, <a href={`mailto:${c.email}`}>{c.email}</a>
                {c.phone && <>, <a href={`tel:${c.phone}`}>{c.phone}</a></>}
              </div>
            ))}
          </li>
        ))}
      </ul>
    </Section>
  );
}

export function MyLessons() {
  const { t } = useTranslation();
  const week = useWeek();
  const [open, setOpen] = useState<Lesson | null>(null);
  return (
    <>
      {open && <Marking key={open.id} lesson={open} done={() => setOpen(null)} />}
      <Section title={t("nav.lessons")}>
        <WeekPicker monday={week.monday} setMonday={week.setMonday} />
        <LessonTable rows={week.lessons.data} error={week.lessons.error} extra={[["", (l) => (l.state === "planned" || l.state === "cancelled_teacher") && (
          <button type="button" onClick={() => { setOpen(l); window.scrollTo(0, 0); }}>{t("marking.mark")}</button>
        )]]} />
      </Section>
      <Contacts lessons={week.lessons.data ?? []} />
    </>
  );
}
