/** Places to be confirmed for the next term. */
import { lessons, type Reenrolment } from "../../api/lessons";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { useCourseName } from "../joining/fields";

export function Reenrolments({ onChanged }: { onChanged: () => Promise<void> }) {
  const { t } = useI18n();
  const { data, error, reload } = useLoad(lessons.myReenrolments);
  const changed = async () => {
    await reload();
    await onChanged();
  };
  if (!error && !data?.length) return null;
  return (
    <>
      <h2>{t("family.reenrolment")}</h2>
      <ErrorMessage error={error} />
      {data?.map((row) => <Card key={row.enrolment_id} row={row} onChanged={changed} />)}
    </>
  );
}

function Card({ row, onChanged }: { row: Reenrolment; onChanged: () => Promise<void> }) {
  const { t, language } = useI18n();
  const courseName = useCourseName();
  const submit = useSubmit();
  const title = `${t("family.nextTerm", { number: row.term.number, year: row.term.year_name })}: ${row.student_name}, ${courseName(row.course)}`;

  function answer(value: "confirm" | "decline") {
    if (value === "decline" && !window.confirm(t("family.reenrolmentDeclineConfirm"))) return;
    submit.run(async () => {
      try {
        await lessons.answer(row.enrolment_id, value);
      } finally {
        await onChanged();
      }
    });
  }

  return (
    <section className="card" aria-label={title}>
      <h3>{title}</h3>
      <p>
        {t(`weekday.${row.weekday}`)} {row.start} ({t("common.minutes", { minutes: row.minutes })}) ·{" "}
        {row.teacher_name} · {row.building}, {row.room}
      </p>
      <p>
        {t(`reenrolment.status.${row.status}`)}
        {row.status === "pending" && ` (${t("reenrolment.until", { date: formatDate(row.deadline, language) })})`}
      </p>
      {row.status === "pending" && (
        <div className="actions">
          <button type="button" disabled={submit.busy} onClick={() => answer("confirm")}>
            {t("family.reenrolmentConfirm")}
          </button>
          <button type="button" disabled={submit.busy} onClick={() => answer("decline")}>
            {t("family.reenrolmentDecline")}
          </button>
        </div>
      )}
      <ErrorMessage error={submit.error} />
    </section>
  );
}
