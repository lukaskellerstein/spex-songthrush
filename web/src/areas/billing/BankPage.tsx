/** The bank statement: loading it, and sorting by hand what did not match. */
import { useState } from "react";
import { Link } from "react-router";

import { billing, type BankRow, type Invoice, type Loaded } from "../../api/billing";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, formatMoney } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { TextField } from "../joining/fields";
import { HoldBanner } from "./HoldBanner";

export function BankPage() {
  const { t } = useI18n();
  const rows = useLoad(billing.rows);
  const invoices = useLoad(billing.invoices);
  const hold = useLoad(billing.hold);
  // A loaded statement also lifts the hold.
  const reload = async () => {
    await Promise.all([rows.reload(), invoices.reload(), hold.reload()]);
  };
  const unpaid = invoices.data?.filter((invoice) => invoice.state === "unpaid") ?? [];
  const unmatched = rows.data?.filter((row) => row.state === "unmatched") ?? [];
  const sorted = rows.data?.filter((row) => row.state !== "unmatched") ?? [];
  const card = (row: BankRow) => <RowCard key={row.id} row={row} unpaid={unpaid} onChanged={reload} />;
  return (
    <>
      <h1>{t("bank.title")}</h1>
      <HoldBanner hold={hold.data} onCleared={hold.reload} />
      <Upload onLoaded={reload} />
      <ErrorMessage error={rows.error ?? invoices.error ?? hold.error} />
      {rows.data === null && !rows.error && <p>{t("app.loading")}</p>}
      {rows.data && (
        <>
          <h2>{t("bank.unmatched")}</h2>
          {unmatched.length === 0 && <p className="muted">{t("bank.noUnmatched")}</p>}
          {unmatched.map(card)}
          {sorted.length > 0 && (
            <>
              <h2>{t("bank.sorted")}</h2>
              {sorted.map(card)}
            </>
          )}
        </>
      )}
    </>
  );
}

function Upload({ onLoaded }: { onLoaded: () => Promise<void> }) {
  const { t } = useI18n();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<Loaded | null>(null);
  const submit = useSubmit();
  return (
    <form
      aria-label={t("bank.upload")}
      onSubmit={submit.onSubmit(async () => {
        setResult(null);
        setResult(await billing.upload(file!));
        await onLoaded();
      })}
    >
      <label>
        {t("bank.file")}
        <input
          type="file"
          accept=".csv,text/csv"
          onChange={(e) => {
            submit.touched();
            setResult(null);
            setFile(e.target.files?.[0] ?? null);
          }}
        />
      </label>
      <button disabled={submit.busy || !file}>{t("bank.upload")}</button>
      {result && <p role="status">{t("bank.result", { ...result })}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}

function RowCard({ row, unpaid, onChanged }: { row: BankRow; unpaid: Invoice[]; onChanged: () => Promise<void> }) {
  const { t, language } = useI18n();
  const [invoiceId, setInvoiceId] = useState("");
  const [note, setNote] = useState("");
  const submit = useSubmit();
  const amount =
    row.currency === "CZK" ? formatMoney(row.amount, language) : `${row.amount.replace(".", ",")} ${row.currency}`;
  const title = `${formatDate(row.date, language)}, ${amount}, ${row.account_name}`;

  const act = (action: () => Promise<unknown>) =>
    submit.run(async () => {
      try {
        await action();
      } finally {
        await onChanged(); // also after a refusal: someone else may have sorted it
      }
    });

  return (
    <section className="card" aria-label={title}>
      <h3>{title}</h3>
      <p>
        {t("invoice.symbol")}: {row.variable_symbol || "—"}
        {row.message && ` · ${row.message}`}
      </p>
      {row.state === "unmatched" ? (
        <>
          {row.assignable && (
            <form
              aria-label={t("bank.assign")}
              onSubmit={(event) => {
                event.preventDefault();
                act(() => billing.assign(row.id, invoiceId));
              }}
            >
              <label>
                {t("bank.invoice")}
                <select required value={invoiceId} onChange={(e) => setInvoiceId(e.target.value)}>
                  <option value="">{t("common.choose")}</option>
                  {unpaid.map((invoice) => (
                    <option key={invoice.id} value={invoice.id}>
                      {invoice.number}, {invoice.family_name},{" "}
                      {t("invoice.outstanding", { amount: formatMoney(invoice.outstanding, language) })}
                    </option>
                  ))}
                </select>
              </label>
              <button disabled={submit.busy}>{t("bank.assign")}</button>
            </form>
          )}
          <form
            aria-label={t("bank.aside")}
            onSubmit={(event) => {
              event.preventDefault();
              act(() => billing.aside(row.id, note));
            }}
          >
            <TextField label={t("bank.note")} maxLength={500} value={note} onChange={setNote} />
            <button className="secondary" disabled={submit.busy}>
              {t("bank.aside")}
            </button>
          </form>
        </>
      ) : (
        <>
          <p>
            {t(`bank.state.${row.state}`)}
            {row.note && `: ${row.note}`}
            {row.invoice_id && (
              <>
                {" "}
                <Link to={`/office/invoices/${row.invoice_id}`}>{row.invoice_number}</Link>
              </>
            )}
          </p>
          <div className="actions">
            <button
              type="button"
              disabled={submit.busy}
              onClick={() => {
                if (window.confirm(t("bank.undoConfirm", { name: title }))) act(() => billing.undo(row.id));
              }}
            >
              {t("bank.undo")}
            </button>
          </div>
        </>
      )}
      <ErrorMessage error={submit.error} />
    </section>
  );
}
