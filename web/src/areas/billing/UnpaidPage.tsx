/** Families with an invoice 30 days or more past due, and what they owe. */
import { Link } from "react-router";

import { billing } from "../../api/billing";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, formatMoney } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useI18n } from "../../i18n";
import { HoldBanner } from "./HoldBanner";

export function UnpaidPage() {
  const { t, language } = useI18n();
  const { data, error } = useLoad(billing.unpaid);
  const hold = useLoad(billing.hold);
  return (
    <>
      <h1>{t("unpaid.title")}</h1>
      <p>{t("unpaid.hint")}</p>
      <HoldBanner hold={hold.data} onCleared={hold.reload} />
      <ErrorMessage error={error ?? hold.error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data?.length === 0 && <p className="muted">{t("unpaid.empty")}</p>}
      {data?.map((family) => (
        <section key={family.family_id} className="card" aria-label={family.family_name}>
          <h2>{family.family_name}</h2>
          <p>
            {[family.parent_name, family.phone, family.email].filter(Boolean).join(" · ")}
          </p>
          <p>
            <strong>{t("unpaid.owed", { amount: formatMoney(family.owed, language) })}</strong>
          </p>
          <ul>
            {family.invoices.map((invoice) => (
              <li key={invoice.id}>
                <Link to={`/office/invoices/${invoice.id}`}>{invoice.number}</Link>, {t("invoice.due")}{" "}
                {formatDate(invoice.due_on, language)}:{" "}
                {t("invoice.outstanding", { amount: formatMoney(invoice.outstanding, language) })}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}
