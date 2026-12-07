// Does the child go on next term?
import { Link } from "react-router-dom";
import { api } from "../api";
import { useLanguage, type Key } from "../i18n";
import { Act, useData } from "../ui";
import { useDates } from "./Lessons";

interface Confirmation {
  id: string;
  student: string;
  course_cs: string;
  course_en: string;
  answer: string;
  unpaid: boolean;
  deadline: string;
  time: { weekday: number; start: string; teacher: string } | null;
}

export function GoOn() {
  const { t, language } = useLanguage();
  const date = useDates();
  const [items, reload] = useData<Confirmation[]>("school/my/reenrolment");
  const answer = (id: string, go_on: boolean) => api("POST", `school/my/reenrolment/${id}`, { go_on });
  return (
    <section>
      <h1>{t("parent.goon.title")}</h1>
      {items?.length === 0 && <p>{t("common.empty")}</p>}
      {items?.map((c) => (
        <article key={c.id}>
          <h2>{c.student}: {language === "en" ? c.course_en : c.course_cs}</h2>
          {c.time && <p>{t(`parent.day.${c.time.weekday}` as Key)} {c.time.start}, {c.time.teacher}</p>}
          <p>{t(`parent.goon.answer.${c.answer}` as Key)}</p>
          {c.answer === "waiting" && (
            <>
              <p>{t("parent.goon.until")} {date(c.deadline)}</p>
              {c.unpaid ? (
                <p role="alert">{t("parent.goon.unpaid")} <Link to="/parent/invoices">{t("parent.nav.invoices")}</Link></p>
              ) : (
                <Act label={t("parent.goon.yes")} done={reload} run={() => answer(c.id, true)} />
              )}
              <Act label={t("parent.goon.no")} done={reload} run={() => answer(c.id, false)} />
            </>
          )}
        </article>
      ))}
    </section>
  );
}
