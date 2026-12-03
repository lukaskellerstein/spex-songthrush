import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useGet } from "../../../api/hooks";
import { LessonTable, type Lesson } from "../../../components/lessons";
import { Section } from "../../../components/ui";
import { Marking } from "../../teacher/marking/Marking";

export function Unmarked() {
  const { t } = useTranslation();
  const found = useGet<{ unmarked: Lesson[]; cancelled_group_lessons: Lesson[] }>("school", "/lessons/unmarked");
  const [open, setOpen] = useState<Lesson | null>(null);
  return (
    <>
      {open && <Marking key={open.id} lesson={open} done={() => setOpen(null)} />}
      <Section title={t("nav.unmarked")}>
        <LessonTable rows={found.data?.unmarked} error={found.error} extra={[["", (l) => <button type="button" className="link" onClick={() => setOpen(l)}>{t("marking.mark")}</button>]]} />
      </Section>
      <Section title={t("marking.neverMoved")}>
        <LessonTable rows={found.data?.cancelled_group_lessons} />
      </Section>
    </>
  );
}
