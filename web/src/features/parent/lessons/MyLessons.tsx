import { useTranslation } from "react-i18next";
import { LessonTable, useWeek, WeekPicker } from "../../../components/lessons";
import { Section } from "../../../components/ui";
import { Excuse } from "../attendance/Excuse";

export function MyLessons() {
  const { t } = useTranslation();
  const week = useWeek();
  return (
    <Section title={t("nav.lessons")}>
      <WeekPicker monday={week.monday} setMonday={week.setMonday} />
      <LessonTable rows={week.lessons.data} error={week.lessons.error} extra={[["", (l) => <Excuse lesson={l} />]]} />
    </Section>
  );
}
