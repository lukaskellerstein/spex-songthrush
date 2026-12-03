import { useState } from "react";
import { useTranslation } from "react-i18next";
import { LessonTable, useWeek, WeekPicker, type Lesson } from "../../../components/lessons";
import { Section } from "../../../components/ui";
import { Marking } from "../marking/Marking";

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
    </>
  );
}
