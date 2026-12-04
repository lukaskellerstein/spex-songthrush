/** Trial lessons in a timetable, and what the office should look at. */
import { Link } from "react-router";

import { lessons, type TrialLesson } from "../../api/lessons";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useI18n, type MessageKey } from "../../i18n";

export function TrialCard({ trial }: { trial: TrialLesson }) {
  const { t, language } = useI18n();
  const title = `${formatDate(trial.date, language)} ${trial.start}, ${t("trial.lesson")}, ${trial.student.name}`;
  return (
    <section className="card" aria-label={title}>
      <h3>
        {trial.start} ({t("common.minutes", { minutes: trial.minutes })})
        {/* The space is outside: at the badge's own start it is not drawn. */}{" "}
        <span className="badge">{t("trial.lesson")}</span>
      </h3>
      <p>
        {trial.course_name}, {trial.student.name} · {trial.teacher_name} · {trial.building}, {trial.room}
      </p>
      <p className="muted">
        <a href={`tel:${trial.student.phone}`}>{trial.student.phone}</a> ·{" "}
        <a href={`mailto:${trial.student.email}`}>{trial.student.email}</a>
      </p>
    </section>
  );
}

export function AttentionList() {
  const { t, language } = useI18n();
  const { data, error } = useLoad(lessons.attention);
  const inactive = data?.inactive_teacher ?? [];
  const clashes = data?.clashes ?? [];
  return (
    <>
      <ErrorMessage error={error} />
      {inactive.length > 0 && (
        <section className="card" aria-label={t("attention.inactive")}>
          <details>
            <summary className="error">
              {t("attention.inactive")} ({inactive.length})
            </summary>
            <p className="muted">{t("attention.inactiveHint")}</p>
            <ul>
              {inactive.map((one) => (
                <li key={one.id}>
                  {formatDate(one.date, language)} {one.start}, {one.kind === "trial" && `${t("trial.lesson")}, `}
                  {one.course_name}, {one.teacher_name}, {one.room}: {one.students.join(", ")}
                </li>
              ))}
            </ul>
          </details>
        </section>
      )}
      {clashes.length > 0 && (
        <section className="card" aria-label={t("attention.clashes")}>
          <details>
            <summary className="error">
              {t("attention.clashes")} ({clashes.length})
            </summary>
            <p className="muted">{t("attention.clashesHint")}</p>
            <ul>
              {clashes.map((one) => (
                <li key={one.id}>
                  {formatDate(one.date, language)} {one.start}, {one.course_name}, {one.teacher_name}:{" "}
                  <Link to={`/office/families/${one.family_id}`}>{one.student_name}</Link> ·{" "}
                  {t(`attention.${one.code}` as MessageKey)}
                </li>
              ))}
            </ul>
          </details>
        </section>
      )}
    </>
  );
}
