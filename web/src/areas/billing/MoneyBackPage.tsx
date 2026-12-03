/** Money back for lessons never made up: what waits, and recording a repayment. */
import { useState } from "react";

import { billing, type Credit } from "../../api/billing";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, formatMoney } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { TextField } from "../joining/fields";

export function MoneyBackPage() {
  const { t } = useI18n();
  const { data, error, reload } = useLoad(billing.credits);
  const waiting = data?.filter((credit) => credit.remaining > 0) ?? [];
  const used = data?.filter((credit) => credit.remaining === 0) ?? [];
  const card = (credit: Credit) => <CreditCard key={credit.id} credit={credit} onChanged={reload} />;
  return (
    <>
      <h1>{t("moneyBack.title")}</h1>
      <p>{t("moneyBack.hint")}</p>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data && (
        <>
          <h2>{t("moneyBack.waiting")}</h2>
          {waiting.length === 0 && <p className="muted">{t("moneyBack.empty")}</p>}
          {waiting.map(card)}
          {used.length > 0 && (
            <>
              <h2>{t("moneyBack.used")}</h2>
              {used.map(card)}
            </>
          )}
        </>
      )}
    </>
  );
}

function CreditCard({ credit, onChanged }: { credit: Credit; onChanged: () => Promise<void> }) {
  const { t, language } = useI18n();
  const [note, setNote] = useState("");
  const submit = useSubmit();
  const title = `${credit.family_name || t("invoices.unknownFamily")}: ${credit.student_name}, ${formatDate(
    credit.lesson_date,
    language,
  )}`;
  return (
    <section className="card" aria-label={title}>
      <h3>{title}</h3>
      <p>
        {credit.course_name_cs} · {formatMoney(credit.amount, language)}
        {credit.remaining > 0 && ` · ${t("moneyBack.remaining", { amount: formatMoney(credit.remaining, language) })}`}
      </p>
      {credit.uses.length > 0 && (
        <ul>
          {credit.uses.map((use, index) => (
            <li key={index}>
              {use.invoice_number
                ? t("moneyBack.onInvoice", { number: use.invoice_number })
                : t("moneyBack.repaidOn", { date: formatDate(use.date, language) })}
              : {formatMoney(use.amount, language)}
              {use.note && ` (${use.note})`}
            </li>
          ))}
        </ul>
      )}
      {credit.remaining > 0 && (
        <form
          aria-label={t("moneyBack.repay")}
          onSubmit={(event) => {
            event.preventDefault();
            const amount = formatMoney(credit.remaining, language);
            if (!window.confirm(t("moneyBack.repayConfirm", { amount, name: title }))) return;
            submit.run(async () => {
              try {
                await billing.repaid(credit.id, note);
              } finally {
                await onChanged();
              }
            });
          }}
        >
          <TextField label={t("moneyBack.note")} required={false} maxLength={500} value={note} onChange={setNote} />
          <button disabled={submit.busy}>{t("moneyBack.repay")}</button>
        </form>
      )}
      <ErrorMessage error={submit.error} />
    </section>
  );
}
