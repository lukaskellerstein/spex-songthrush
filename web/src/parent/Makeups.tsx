// Booking a make-up lesson.
import { api } from "../api";
import { useLanguage } from "../i18n";
import type { Lesson } from "../lessons";
import { Act, useData } from "../ui";
import { useDates } from "./Lessons";

interface Makeups {
  blocked: boolean;
  rights: { id: string; student: string; course_cs: string; course_en: string; missed: string; times: Lesson[] }[];
}

export function MyMakeups() {
  const { t, language } = useLanguage();
  const date = useDates();
  const [data, reload] = useData<Makeups>("school/my/makeups");
  return (
    <section>
      <h1>{t("parent.makeups.title")}</h1>
      {data?.blocked && <p role="alert">{t("parent.error.blocked_unpaid")}</p>}
      {data?.rights.length === 0 && <p>{t("parent.makeups.none")}</p>}
      {data?.rights.map((r) => (
        <article key={r.id}>
          <h2>{r.student}: {language === "en" ? r.course_en : r.course_cs}</h2>
          <p>{t("parent.makeups.missed")} {date(r.missed)}</p>
          {r.times.length === 0 && <p>{t("parent.makeups.noTimes")}</p>}
          {!data.blocked && r.times.map((x) => (
            <div key={x.id}>
              {date(x.date)} {x.start}, {x.teacher}, {x.room}{" "}
              <Act label={t("parent.makeups.book")} done={reload}
                run={() => api("POST", `school/my/makeups/${r.id}/book`, { lesson_id: x.id })} />
            </div>
          ))}
        </article>
      ))}
    </section>
  );
}
