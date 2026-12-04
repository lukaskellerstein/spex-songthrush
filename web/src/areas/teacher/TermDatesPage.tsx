/** The current and coming school years, for a teacher to read: terms, breaks, holidays. */
import { school } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { today } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useI18n } from "../../i18n";
import { formatRange, Terms } from "../year/Terms";

export function TermDatesPage() {
  const { t, language } = useI18n();
  const { data, error } = useLoad(school.years);
  // A year is over once its last term has ended. The API lists them by their start.
  const years = data?.filter((year) => year.terms.some((term) => term.end >= today()));
  return (
    <>
      <h1>{t("years.title")}</h1>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {years?.length === 0 && <p className="muted">{t("termDates.empty")}</p>}
      {years?.map((year) => (
        <section key={year.id} className="card" aria-labelledby={`year-${year.id}`}>
          <h2 id={`year-${year.id}`}>{year.name}</h2>
          <Terms year={year} />
          <h3>{t("years.breaks")}</h3>
          {year.breaks.length === 0 && <p className="muted">{t("years.noBreaks")}</p>}
          <ul>
            {year.breaks.map((item) => (
              <li key={item.id}>
                {item.name}: {formatRange(item, language)}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}
