// The family's invoices.
import { useLanguage, type Key } from "../i18n";
import { useData } from "../ui";
import { useDates } from "./Lessons";

interface Invoice {
  id: string; number: string; status: string; total: number; due_on: string; correction_number: string | null;
}

export function MyInvoices() {
  const { t, language } = useLanguage();
  const date = useDates();
  const [items] = useData<Invoice[]>("billing/my/invoices");
  const pdf = (id: string, correction = false) => `/api/billing/my/invoices/${id}/pdf?lang=${language}&correction=${correction}`;
  return (
    <section>
      <h1>{t("parent.invoices.title")}</h1>
      {items?.length === 0 && <p>{t("common.empty")}</p>}
      {items?.map((i) => (
        <article key={i.id}>
          <h2>{i.number}: {i.total.toLocaleString(language)} CZK</h2>
          <p>{t(`parent.invoices.status.${i.status}` as Key)}. {t("parent.invoices.due")} {date(i.due_on)}</p>
          <p>
            <a href={pdf(i.id)} target="_blank" rel="noreferrer">{t("parent.invoices.pdf")}</a>
            {i.correction_number && <> <a href={pdf(i.id, true)} target="_blank" rel="noreferrer">{t("parent.invoices.correction")}</a></>}
          </p>
        </article>
      ))}
    </section>
  );
}
