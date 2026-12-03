/** The director's numbers; the office sees the same. */
import { useCallback, useState, type ReactNode } from "react";
import { Link } from "react-router";

import { numbers, type Numbers } from "../../api/numbers";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, formatMoney, today } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useI18n } from "../../i18n";

/** "1,75" from 105 minutes, rounded down. */
function hours(minutes: number): string {
  const hundredths = Math.floor((minutes * 100) / 60);
  return `${Math.floor(hundredths / 100)},${String(hundredths % 100).padStart(2, "0")}`;
}

/** "9/2026" from "2026-09". */
function shortMonth(month: string): string {
  const [year, number] = month.split("-");
  return `${Number(number)}/${year}`;
}

function monthsOf(start: string, end: string): string[] {
  const months: string[] = [];
  let [year, month] = start.split("-").map(Number);
  for (;;) {
    const text = `${year}-${String(month).padStart(2, "0")}`;
    if (text > end.slice(0, 7)) return months;
    months.push(text);
    if (++month > 12) [year, month] = [year + 1, 1];
  }
}

/** Rows of named columns; on a phone each cell carries its column's name. */
function Table({ label, columns, rows }: { label: string; columns: string[]; rows: [string, ...ReactNode[]][] }) {
  return (
    <section className="card" aria-label={label}>
      <h2>{label}</h2>
      <table>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column}>{column}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([key, ...cells]) => (
            <tr key={key}>
              {cells.map((cell, index) => (
                <td key={columns[index]} data-label={columns[index]}>
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function SchoolNumbers({ data }: { data: Numbers }) {
  const { t, language } = useI18n();
  const term = data.terms.find((one) => one.id === data.term_id);
  const months = term ? monthsOf(term.start, term.end) : [];
  const counts = [t("numbers.students"), t("numbers.waiting")];
  return (
    <>
      <Table
        label={t("numbers.byCourse")}
        columns={[t("numbers.course"), ...counts]}
        rows={[
          ...data.instruments.map(
            (row): [string, ...ReactNode[]] => [
              row.instrument,
              t(`instrument.${row.instrument}`),
              row.students,
              row.waiting,
            ],
          ),
          ...data.groups.map(
            (row): [string, ...ReactNode[]] => [row.course_id, row.name_cs, row.students, row.waiting],
          ),
        ]}
      />
      <Table
        label={t("numbers.rooms", { date: formatDate(data.week, language) })}
        columns={[t("place.room"), t("numbers.booked"), t("numbers.open"), t("numbers.fill")]}
        rows={data.rooms.map((row) => [
          row.room_id,
          `${row.building}, ${row.room}`,
          hours(row.booked_minutes),
          hours(row.open_minutes),
          row.open_minutes ? `${Math.round((row.booked_minutes * 100) / row.open_minutes)} %` : "–",
        ])}
      />
      <Table
        label={t("numbers.teachers")}
        columns={[t("place.teacher"), ...months.map(shortMonth)]}
        rows={data.teachers.map((row) => [
          row.teacher_id,
          row.name,
          ...months.map((month) => hours(row.minutes[month] ?? 0)),
        ])}
      />
      <Table
        label={t("numbers.lessons")}
        columns={[
          t("numbers.course"),
          t("numbers.held"),
          t("numbers.excused"),
          t("numbers.notExcused"),
          t("numbers.cancelled"),
        ]}
        rows={data.lessons.map((row) => [
          row.course.id,
          row.course.name_cs,
          row.held,
          row.excused,
          row.not_excused,
          row.cancelled,
        ])}
      />
    </>
  );
}

/** Billing's part: it loads apart, so one service out of reach hides only its own. */
function Unpaid() {
  const { t, language } = useI18n();
  const { data, error } = useLoad(numbers.unpaid);
  return (
    <section className="card" aria-label={t("numbers.unpaid")}>
      <h2>{t("numbers.unpaid")}</h2>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data && (
        <>
          <p>
            <strong>{t("unpaid.owed", { amount: formatMoney(data.owed, language) })}</strong>
          </p>
          <ul>
            {data.invoices.map((invoice) => (
              <li key={invoice.id}>
                <Link to={`/office/invoices/${invoice.id}`}>{invoice.number}</Link>, {invoice.family_name},{" "}
                {t("invoice.due")} {formatDate(invoice.due_on, language)}:{" "}
                {t("invoice.outstanding", { amount: formatMoney(invoice.outstanding, language) })}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

export function NumbersPage() {
  const { t } = useI18n();
  const [termId, setTermId] = useState("");
  const [week, setWeek] = useState(today);
  const load = useCallback(() => numbers.school(termId, week), [termId, week]);
  const { data, error } = useLoad(load);
  // The choices stay on screen while another term or week loads.
  const [terms, setTerms] = useState<Numbers["terms"]>([]);
  if (data && data.terms !== terms) setTerms(data.terms);
  return (
    <>
      <h1>{t("numbers.title")}</h1>
      <div className="narrow">
        <label>
          {t("numbers.term")}
          <select value={termId || (data?.term_id ?? "")} onChange={(e) => setTermId(e.target.value)}>
            {terms.map((term) => (
              <option key={term.id} value={term.id}>
                {t("numbers.termName", { year: term.year, number: term.number })}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("numbers.week")}
          <input type="date" value={week} onChange={(e) => e.target.value && setWeek(e.target.value)} />
        </label>
      </div>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data && <SchoolNumbers data={data} />}
      <Unpaid />
    </>
  );
}
