/** A school year's terms as read: the office's editor and the teachers' page. */
import type { DateRange, Year } from "../../api/school";
import { formatDate } from "../../components/format";
import { useI18n } from "../../i18n";

export function formatRange(range: DateRange, language: "cs" | "en"): string {
  const date = (iso: string) => formatDate(iso, language);
  return range.start === range.end ? date(range.start) : `${date(range.start)} – ${date(range.end)}`;
}

export function Terms({ year }: { year: Year }) {
  const { t, language } = useI18n();
  const date = (iso: string) => formatDate(iso, language);
  return (
    <>
      {year.terms.map((term) => (
        <div key={term.id}>
          <h3>{t("years.term", { number: term.number })}</h3>
          <p>{formatRange(term, language)}</p>
          <details>
            <summary>{t("years.teachingDates", { count: term.teaching_dates.length })}</summary>
            <ul className="dates" aria-label={t("years.termDates", { number: term.number })}>
              {term.teaching_dates.map((day) => (
                <li key={day}>{date(day)}</li>
              ))}
            </ul>
          </details>
          {term.holidays.length > 0 && (
            <p className="muted">
              {t("years.holidays")}: {term.holidays.map(date).join(", ")}
            </p>
          )}
        </div>
      ))}
    </>
  );
}
