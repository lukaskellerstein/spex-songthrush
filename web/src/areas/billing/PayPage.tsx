/** Closing a month, the teachers' hours and pay, and the file for the accountant. */
import { useState } from "react";

import { billing, type ClosedMonth } from "../../api/billing";
import type { ApiError } from "../../api/client";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, formatMoney, today } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";

/** The last two years of months that are over, newest first. */
function endedMonths(): string[] {
  const [year, month] = today().split("-").map(Number);
  return Array.from({ length: 24 }, (_, back) => new Date(Date.UTC(year, month - 2 - back, 1)).toISOString().slice(0, 7));
}

function monthName(month: string): string {
  return new Intl.DateTimeFormat("cs-CZ", { month: "long", year: "numeric", timeZone: "UTC" }).format(
    new Date(`${month}-01T00:00:00Z`),
  );
}

/** "1,75" from 105 minutes, rounded down as in the file. */
function hours(minutes: number): string {
  const hundredths = Math.floor((minutes * 100) / 60);
  return `${Math.floor(hundredths / 100)},${String(hundredths % 100).padStart(2, "0")}`;
}

export function PayPage() {
  const { t } = useI18n();
  const closed = useLoad(billing.months);
  return (
    <>
      <h1>{t("pay.title")}</h1>
      <ErrorMessage error={closed.error} />
      {closed.data === null && !closed.error && <p>{t("app.loading")}</p>}
      {closed.data && (
        <>
          <Close closed={closed.data.map((one) => one.month)} onClosed={closed.reload} />
          <h2>{t("pay.closed")}</h2>
          {closed.data.length === 0 && <p className="muted">{t("pay.empty")}</p>}
          {/* The API lists the newest first; the older ones start closed. */}
          {closed.data.map((month, index) => (
            <Month key={month.month} month={month} open={index === 0} />
          ))}
        </>
      )}
    </>
  );
}

function Close({ closed, onClosed }: { closed: string[]; onClosed: () => Promise<void> }) {
  const { t } = useI18n();
  const [month, setMonth] = useState("");
  const submit = useSubmit();
  const open = endedMonths().filter((one) => !closed.includes(one));
  return (
    <form
      aria-label={t("pay.close")}
      onSubmit={(event) => {
        event.preventDefault();
        if (!window.confirm(t("pay.closeConfirm", { month: monthName(month) }))) return;
        submit.run(async () => {
          await billing.closeMonth(month);
          setMonth("");
          await onClosed();
        });
      }}
    >
      <label>
        {t("pay.month")}
        <select
          required
          value={month}
          onChange={(e) => {
            submit.touched();
            setMonth(e.target.value);
          }}
        >
          <option value="">{t("common.choose")}</option>
          {open.map((one) => (
            <option key={one} value={one}>
              {monthName(one)}
            </option>
          ))}
        </select>
      </label>
      <button disabled={submit.busy}>{t("pay.close")}</button>
      {submit.done && !month && <p role="status">{t("pay.done")}</p>}
      <ErrorMessage error={submit.error} />
      {submit.error && <Reasons error={submit.error} />}
    </form>
  );
}

/** The lessons not marked, or the teachers without a rate, that stopped the close. */
function Reasons({ error }: { error: ApiError }) {
  const { t, language } = useI18n();
  if (error.code === "month_unmarked") {
    const lessons = (error.params.lessons ?? []) as {
      lesson_id: string;
      date: string;
      start: string;
      teacher_name: string;
    }[];
    return (
      <>
        <p>{t("pay.unmarked")}</p>
        <ul>
          {lessons.map((lesson) => (
            <li key={lesson.lesson_id}>
              {formatDate(lesson.date, language)} {lesson.start}, {lesson.teacher_name}
            </li>
          ))}
        </ul>
      </>
    );
  }
  if (error.code === "rate_not_set") {
    const teachers = (error.params.teachers ?? []) as { teacher_id: string; teacher_name: string }[];
    return (
      <>
        <p>{t("pay.noRate")}</p>
        <ul>
          {teachers.map((teacher) => (
            <li key={teacher.teacher_id}>{teacher.teacher_name}</li>
          ))}
        </ul>
      </>
    );
  }
  return null;
}

function Month({ month, open }: { month: ClosedMonth; open: boolean }) {
  const { t, language } = useI18n();
  const name = monthName(month.month);
  return (
    <section className="card" aria-label={name}>
      <details open={open}>
        <summary>
          <h3>{name}</h3>
        </summary>
        <p className="muted">{t("pay.closedOn", { date: formatDate(month.closed_on, language) })}</p>
        {month.rows.length === 0 ? (
          <p>{t("pay.nothing")}</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>{t("pay.teacher")}</th>
                <th>{t("pay.individual")}</th>
                <th>{t("pay.group")}</th>
                <th>{t("pay.total")}</th>
                <th>{t("pay.amount")}</th>
              </tr>
            </thead>
            <tbody>
              {month.rows.map((row) => (
                <tr key={row.teacher_id}>
                  <td data-label={t("pay.teacher")}>{row.teacher_name}</td>
                  <td data-label={t("pay.individual")}>{hours(row.individual_minutes)}</td>
                  <td data-label={t("pay.group")}>{hours(row.group_minutes)}</td>
                  <td data-label={t("pay.total")}>{hours(row.individual_minutes + row.group_minutes)}</td>
                  <td data-label={t("pay.amount")}>{formatMoney(row.pay, language)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p>
          <a href={billing.payFile(month.month)} download>
            {t("pay.download", { month: name })}
          </a>
        </p>
      </details>
    </section>
  );
}
