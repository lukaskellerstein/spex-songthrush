/** The family's invoices: reading, printing and, where offered, paying by card. */
import { useCallback } from "react";
import { Link, useParams } from "react-router";

import { billing, provider } from "../../api/billing";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, formatMoney } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { Document, stateKey } from "../billing/Document";

export function InvoicesPage() {
  const { t, language } = useI18n();
  const { data, error } = useLoad(billing.mine);
  return (
    <>
      <h1>{t("myInvoices.title")}</h1>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data?.length === 0 && <p className="muted">{t("myInvoices.empty")}</p>}
      {data?.map((invoice) => {
        const title = t("invoice.title", { number: invoice.number });
        return (
          <section key={invoice.id} className="card" aria-label={title}>
            <h2>
              <Link to={`/family/invoices/${invoice.id}`}>{title}</Link>
            </h2>
            <p>
              {language === "cs" ? invoice.term_name_cs : invoice.term_name_en} ·{" "}
              {formatMoney(invoice.total, language)} · {t("invoice.due")} {formatDate(invoice.due_on, language)}
            </p>
            <p>
              <strong>{t(stateKey(invoice))}</strong>
            </p>
          </section>
        );
      })}
    </>
  );
}

export function InvoicePage() {
  const { t, language } = useI18n();
  const { invoiceId } = useParams();
  const load = useCallback(() => billing.myInvoice(invoiceId!), [invoiceId]);
  const { data, error, reload } = useLoad(load);
  const submit = useSubmit();

  const pay = () =>
    submit.run(async () => {
      try {
        provider.open((await billing.pay(invoiceId!)).url);
      } catch (refusal) {
        await reload(); // it may have been paid meanwhile
        throw refusal;
      }
    });

  return (
    <>
      <p className="no-print">
        <Link to="/family/invoices">{t("myInvoices.back")}</Link>
      </p>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data && (
        <>
          <div className="actions no-print">
            {data.state === "unpaid" && data.card !== false && (
              <button type="button" disabled={submit.busy} onClick={pay}>
                {t("myInvoices.pay", { amount: formatMoney(data.outstanding, language) })}
              </button>
            )}
            <button type="button" onClick={() => window.print()}>
              {t("invoice.print")}
            </button>
          </div>
          <ErrorMessage error={submit.error} />
          {/* The invoice itself is in the family's language. */}
          <Document invoice={data} language={data.language} />
        </>
      )}
    </>
  );
}
