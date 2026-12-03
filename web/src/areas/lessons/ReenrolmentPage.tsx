/** The office opens confirmation for a term and follows who has answered. */
import { useCallback, useState } from "react";

import { ApiError } from "../../api/client";
import { lessons, type Round } from "../../api/lessons";
import { school } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, formatMomentDate } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { TextField, useCourseName } from "../joining/fields";

export function ReenrolmentPage() {
  const { t } = useI18n();
  const years = useLoad(school.years);
  const [termId, setTermId] = useState("");
  return (
    <>
      <h1>{t("reenrolment.title")}</h1>
      <ErrorMessage error={years.error} />
      <div className="narrow">
        <label>
          {t("reenrolment.term")}
          <select value={termId} onChange={(e) => setTermId(e.target.value)}>
            <option value="">{t("common.choose")}</option>
            {years.data?.flatMap((year) =>
              year.terms.map((term) => (
                <option key={term.id} value={term.id}>
                  {year.name}, {t("years.term", { number: term.number })}
                </option>
              )),
            )}
          </select>
        </label>
      </div>
      {termId && <RoundView key={termId} termId={termId} />}
    </>
  );
}

function RoundView({ termId }: { termId: string }) {
  const { t } = useI18n();
  const load = useCallback(() => lessons.round(termId), [termId]);
  const { data, error, reload } = useLoad(load);
  return (
    <>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data && <DeadlineForm round={data} onSaved={reload} />}
      {data?.deadline && <Notify round={data} onSent={reload} />}
      {data?.deadline && data.rows.length === 0 && <p className="muted">{t("reenrolment.empty")}</p>}
      {data?.rows.map((row) => <PlaceCard key={row.enrolment_id} row={row} onChanged={reload} />)}
    </>
  );
}

function DeadlineForm({ round, onSaved }: { round: Round; onSaved: () => Promise<void> }) {
  const { t } = useI18n();
  const [deadline, setDeadline] = useState(round.deadline ?? "");
  const submit = useSubmit();
  return (
    <form
      aria-label={t("reenrolment.open")}
      onSubmit={submit.onSubmit(async () => {
        await lessons.openRound(round.term_id, deadline);
        await onSaved();
      })}
    >
      <TextField
        label={t("reenrolment.deadline")}
        type="date"
        value={deadline}
        onChange={(value) => {
          submit.touched();
          setDeadline(value);
        }}
      />
      <button disabled={submit.busy}>{t(round.deadline ? "reenrolment.moveDeadline" : "reenrolment.open")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}

/** Write to the families with a place waiting for an answer. */
function Notify({ round, onSent }: { round: Round; onSent: () => Promise<void> }) {
  const { t, language } = useI18n();
  const submit = useSubmit();
  const [families, setFamilies] = useState<number | null>(null);

  function send() {
    if (!window.confirm(t("reenrolment.notifyConfirm"))) return;
    setFamilies(null);
    submit.run(async () => {
      setFamilies((await lessons.notify(round.term_id)).families);
      await onSent();
    });
  }

  return (
    <>
      {round.notified_at && (
        <p className="muted">{t("reenrolment.notified", { date: formatMomentDate(round.notified_at, language) })}</p>
      )}
      <button type="button" disabled={submit.busy} onClick={send}>
        {t("reenrolment.notify")}
      </button>
      {families !== null && <p role="status">{t("reenrolment.sent", { families })}</p>}
      <ErrorMessage error={submit.error} />
    </>
  );
}

function PlaceCard({ row, onChanged }: { row: Round["rows"][number]; onChanged: () => Promise<void> }) {
  const { t, language } = useI18n();
  const courseName = useCourseName();
  const submit = useSubmit();
  const title = `${row.student_name}: ${courseName(row.course)}`;

  function decide(answer: "confirm" | "decline") {
    const question = answer === "confirm" ? "reenrolment.confirmConfirm" : "reenrolment.declineConfirm";
    if (!window.confirm(t(question, { name: title }))) return;
    submit.run(async () => {
      await lessons.decide(row.enrolment_id, answer);
      await onChanged();
    });
  }

  return (
    <section className="card" aria-label={title}>
      <h2>{title}</h2>
      <p>
        {row.family_name} · {t(`weekday.${row.weekday}`)} {row.start}, {row.teacher_name}, {row.building},{" "}
        {row.room}
      </p>
      <p>
        {t(`reenrolment.status.${row.status}`)}
        {row.status === "pending" && ` (${t("reenrolment.until", { date: formatDate(row.deadline, language) })})`}
      </p>
      {row.problem && <ErrorMessage error={new ApiError(409, row.problem)} />}
      {row.status === "pending" && (
        <div className="actions">
          <button type="button" disabled={submit.busy} onClick={() => decide("confirm")}>
            {t("reenrolment.confirm")}
          </button>
          <button type="button" disabled={submit.busy} onClick={() => decide("decline")}>
            {t("reenrolment.decline")}
          </button>
        </div>
      )}
      <ErrorMessage error={submit.error} />
    </section>
  );
}
