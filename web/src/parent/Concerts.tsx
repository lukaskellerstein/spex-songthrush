// Concerts the family's children play at.
import { useLanguage } from "../i18n";
import { useData } from "../ui";
import { useDates } from "./Lessons";

interface Concert {
  title: string; date: string; start: string; end: string; room: string; building: string;
  parts: { student: string; piece: string; teacher: string }[];
}

export function MyConcerts() {
  const { t } = useLanguage();
  const date = useDates();
  const [concerts] = useData<Concert[]>("school/my/concerts");
  return (
    <section>
      <h1>{t("parent.concerts.title")}</h1>
      {concerts?.length === 0 && <p>{t("parent.concerts.none")}</p>}
      {concerts?.map((c) => (
        <article key={c.date + c.title}>
          <h2>{c.title}</h2>
          <p>{date(c.date)}, {c.start}–{c.end}, {c.room} ({c.building})</p>
          {c.parts.map((p, i) => (
            <p key={i}>{p.student}: {p.piece} ({t("parent.concerts.teacher")} {p.teacher})</p>
          ))}
        </article>
      ))}
    </section>
  );
}
