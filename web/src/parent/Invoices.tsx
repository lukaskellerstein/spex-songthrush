// The family's invoices, and paying them by card.
import { useState } from "react";
import { api } from "../api";
import { useLanguage, type Key } from "../i18n";
import { Act, useData } from "../ui";
import { useDates } from "./Lessons";

interface Invoice {
  id: string; number: string; status: string; total: number; due_on: string; correction_number: string | null;
}

// The card provider is a test one: a real one sends the parent to its own page instead.
function Card({ id, done }: { id: string; done: () => void }) {
  const { t } = useLanguage();
  const [payment, setPayment] = useState<string>();
  const [failed, setFailed] = useState(false);
  const finish = (answer: string) => async () => {
    const result = await api<{ status: string }>("POST", `billing/my/card/${payment}`, { answer });
    setPayment(undefined);
    setFailed(result.status !== "paid");
  };
  if (payment) {
    return (
      <p role="group">
        {t("parent.invoices.test")}{" "}
        <Act label={t("parent.invoices.testPay")} done={done} run={finish("success")} />
        <Act label={t("parent.invoices.testDecline")} done={done} run={finish("declined")} />
      </p>
    );
  }
  return (
    <p>
      <Act label={t("parent.invoices.card")} run={async () => {
        const result = await api<{ payment_id: string; url: string }>("POST", `billing/my/invoices/${id}/card`);
        setFailed(false);
        if (result.url) window.location.assign(result.url);
        else setPayment(result.payment_id);
      }} />
      {failed && <span role="alert">{t("parent.invoices.failed")}</span>}
    </p>
  );
}

export function MyInvoices() {
  const { t, language } = useLanguage();
  const date = useDates();
  const [items, reload] = useData<Invoice[]>("billing/my/invoices");
  const pdf = (id: string, correction = false) => `/api/billing/my/invoices/${id}/pdf?lang=${language}&correction=${correction}`;
  return (
    <section>
      <h1>{t("parent.invoices.title")}</h1>
      {items?.length === 0 && <p>{t("common.empty")}</p>}
      {items?.map((i) => (
        <article key={i.id}>
          <h2>{i.number}: {i.total.toLocaleString(language)} CZK</h2>
          <p>{t(`parent.invoices.status.${i.status}` as Key)}. {t("parent.invoices.due")} {date(i.due_on)}</p>
          {i.status === "issued" && <Card id={i.id} done={reload} />}
          <p>
            <a href={pdf(i.id)} target="_blank" rel="noreferrer">{t("parent.invoices.pdf")}</a>
            {i.correction_number && <> <a href={pdf(i.id, true)} target="_blank" rel="noreferrer">{t("parent.invoices.correction")}</a></>}
          </p>
        </article>
      ))}
    </section>
  );
}
