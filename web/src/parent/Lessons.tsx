// The children's lessons.
import { api } from "../api";
import { useLanguage, type Key } from "../i18n";
import type { Lesson } from "../lessons";
import { Act, Table, useData } from "../ui";

export function useDates() {
  const { language } = useLanguage();
  return (iso: string) =>
    new Date(`${iso}T12:00:00`).toLocaleDateString(language === "en" ? "en-GB" : "cs-CZ", { weekday: "short", day: "numeric", month: "numeric", year: "numeric" });
}

export function MyLessons() {
  const { t, language } = useLanguage();
  const date = useDates();
  const [lessons, reload] = useData<Lesson[]>("school/my/lessons");
  const now = new Date().toISOString().slice(0, 10);
  const marks = (l: Lesson) =>
    l.students.map((s) => (
      <div key={s.student_id}>
        {s.mark && `${t(`parent.mark.${s.mark}` as Key)}. `}
        {s.note}
        {l.status === "planned" && l.date >= now && !s.excused_at && !s.mark && (
          <Act label={`${t("parent.lessons.excuse")} ${s.name}`} done={reload}
            run={() => api("POST", `school/my/lessons/${l.id}/excuse`, { student_id: s.student_id })} />
        )}
      </div>
    ));
  const course = (l: Lesson) => (language === "en" ? l.course_en : l.course_cs);
  return (
    <section>
      <h1>{t("parent.lessons.title")}</h1>
      <p>{t("parent.lessons.rule")}</p>
      <Table
        head={[t("parent.lessons.date"), t("parent.lessons.time"), t("parent.lessons.course"), t("parent.lessons.child"), t("parent.lessons.teacher"), t("parent.lessons.room"), t("parent.lessons.state"), t("parent.lessons.notes")]}
        rows={lessons?.map((l) => [date(l.date), `${l.start}–${l.end}`,
          l.kind === "regular" ? course(l) : `${course(l)} (${t(`parent.kind.${l.kind}` as Key)})`,
          l.students.map((s) => s.name).join(", "), l.teacher, `${l.room}, ${l.building}`,
          l.status === "planned" ? "" : t(`parent.status.${l.status}` as Key), marks(l)])}
      />
    </section>
  );
}
