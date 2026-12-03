/** The family's rented instruments. */
import { billing } from "../../api/billing";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useI18n } from "../../i18n";
import { DepositLine } from "../billing/DepositLine";

export function RentalsPage() {
  const { t, language } = useI18n();
  const { data, error } = useLoad(billing.myRentals);
  return (
    <>
      <h1>{t("myRentals.title")}</h1>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data?.length === 0 && <p className="muted">{t("myRentals.empty")}</p>}
      {data?.map((rental) => {
        const instrument = language === "cs" ? rental.instrument_cs : rental.instrument_en;
        const title = `${rental.student_name}: ${instrument}`;
        return (
          <section key={rental.id} className="card" aria-label={title}>
            <h2>{title}</h2>
            <p>
              {t("instruments.since", {
                date: formatDate(rental.rented_on, language),
                term: language === "cs" ? rental.term_name_cs : rental.term_name_en,
              })}
            </p>
            {rental.returned_on && (
              <p>
                {t("instruments.returnedLine", { date: formatDate(rental.returned_on, language) })} ·{" "}
                {t(rental.returned_good ? "instruments.good" : "instruments.damaged")}
              </p>
            )}
            <DepositLine rental={rental} />
          </section>
        );
      })}
    </>
  );
}
