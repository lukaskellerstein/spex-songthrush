/** The office previews and issues a term's invoices and sees how they stand. */
import { useCallback, useState } from "react";
import { Link, useParams } from "react-router";

import { billing, type Invoice, type Preview, type Skipped, type Term } from "../../api/billing";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, formatMoney, today } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { Document, Lines, overpaid, stateKey } from "./Document";

export function InvoicesPage() {
  const { t } = useI18n();
  const terms = useLoad(billing.terms);
  const invoices = useLoad(billing.invoices);
  const [termId, setTermId] = useState("");
  const term = terms.data?.find((one) => one.term_id === termId);
  return (
    <>
      <h1>{t("invoices.title")}</h1>
      <ErrorMessage error={terms.error ?? invoices.error} />
      <div className="narrow">
        <label>
          {t("invoices.chooseTerm")}
          <select value={termId} onChange={(e) => setTermId(e.target.value)}>
            <option value="">{t("common.choose")}</option>
            {terms.data?.map((one) => (
              <option key={one.term_id} value={one.term_id}>
                {one.name_cs}
              </option>
            ))}
          </select>
        </label>
      </div>
      {term && <Issue key={term.term_id} term={term} onIssued={invoices.reload} />}
      <h2>{t("invoices.list")}</h2>
      {invoices.data === null && !invoices.error && <p>{t("app.loading")}</p>}
      {invoices.data?.length === 0 && <p className="muted">{t("invoices.empty")}</p>}
      {!!invoices.data?.length && <InvoiceList invoices={invoices.data} />}
    </>
  );
}

const STATUSES = ["all", "unpaid", "overdue", "paid"] as const;
type Status = (typeof STATUSES)[number];

/** Lower case without diacritics, so that "novak" finds "Nováková". */
const plain = (text: string) => text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

/** Overdue: unpaid and due before today. */
const hasStatus = (invoice: Invoice, status: Status) =>
  status === "all" ||
  (status === "overdue" ? invoice.state === "unpaid" && invoice.due_on < today() : invoice.state === status);

function InvoiceList({ invoices }: { invoices: Invoice[] }) {
  const { t, language } = useI18n();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<Status>("all");
  const wanted = plain(search.trim());
  const shown = invoices.filter(
    (invoice) =>
      hasStatus(invoice, status) &&
      [invoice.number, invoice.family_name, invoice.variable_symbol].some((text) => plain(text).includes(wanted)),
  );
  return (
    <>
      <div className="columns">
        <label>
          {t("invoices.search")}
          <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
        </label>
        <label>
          {t("invoices.state")}
          <select value={status} onChange={(e) => setStatus(e.target.value as Status)}>
            {STATUSES.map((one) => (
              <option key={one} value={one}>
                {t(`invoices.status.${one}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p className="muted" aria-live="polite">
        {t("invoices.shown", { shown: shown.length, total: invoices.length })}
      </p>
      {shown.length === 0 && <p className="muted">{t("invoices.noMatch")}</p>}
      {shown.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>{t("invoice.number")}</th>
              <th>{t("invoices.family")}</th>
              <th>{t("invoice.term")}</th>
              <th>{t("invoice.due")}</th>
              <th>{t("invoice.total")}</th>
              <th>{t("invoices.state")}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((invoice) => (
              <tr key={invoice.id}>
                <td data-label={t("invoice.number")}>
                  <Link to={`/office/invoices/${invoice.id}`}>{invoice.number}</Link>
                </td>
                <td data-label={t("invoices.family")}>{invoice.family_name}</td>
                <td data-label={t("invoice.term")}>{invoice.term_name_cs}</td>
                <td data-label={t("invoice.due")}>{formatDate(invoice.due_on, language)}</td>
                <td data-label={t("invoice.total")}>{formatMoney(invoice.total, language)}</td>
                <td data-label={t("invoices.state")}>
                  {t(stateKey(invoice))}
                  {overpaid(invoice) &&
                    ` — ${t("invoice.overpaid", { amount: formatMoney(overpaid(invoice)!, language) })}`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}

function SkippedFamilies({ skipped }: { skipped: Skipped[] }) {
  const { t } = useI18n();
  if (!skipped.length) return null;
  return (
    <div role="alert" className="error">
      <p>{t("invoices.skipped")}</p>
      <ul>
        {skipped.map((family) => (
          <li key={family.family_id}>
            {family.family_name ?? t("invoices.unknownFamily")} ({family.student_names.join(", ")}):{" "}
            {t(`invoices.reason.${family.reason}`)}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Issue({ term, onIssued }: { term: Term; onIssued: () => Promise<void> }) {
  const { t, language } = useI18n();
  const [preview, setPreview] = useState<Preview | null>(null);
  const [issued, setIssued] = useState<{ count: number; skipped: Skipped[] } | null>(null);
  const submit = useSubmit();

  const show = () =>
    submit.run(async () => {
      setIssued(null);
      setPreview(await billing.preview(term.term_id));
    });

  function issue() {
    if (!window.confirm(t("invoices.issueConfirm", { term: term.name_cs, count: preview!.families.length }))) return;
    submit.run(async () => {
      const result = await billing.issue(term.term_id);
      setPreview(null);
      setIssued({ count: result.issued.length, skipped: result.skipped });
      await onIssued();
    });
  }

  return (
    <section aria-label={term.name_cs}>
      <p>{t("invoices.issueFrom", { date: formatDate(term.issue_from, language) })}</p>
      <button type="button" disabled={submit.busy} onClick={show}>
        {t("invoices.preview")}
      </button>
      <ErrorMessage error={submit.error} />
      {issued && (
        <>
          <p role="status">{t("invoices.issuedCount", { count: issued.count })}</p>
          <SkippedFamilies skipped={issued.skipped} />
        </>
      )}
      {preview && (
        <>
          <SkippedFamilies skipped={preview.skipped} />
          {preview.families.length === 0 ? (
            <p className="muted">{t("invoices.nothing")}</p>
          ) : (
            <>
              {preview.families.map((family) => (
                <section key={family.family_id} className="card" aria-label={family.family_name}>
                  <h3>{family.family_name}</h3>
                  <Lines lines={family.lines} total={family.total} language={language} />
                </section>
              ))}
              <button type="button" disabled={submit.busy} onClick={issue}>
                {t("invoices.issue", { count: preview.families.length })}
              </button>
            </>
          )}
        </>
      )}
    </section>
  );
}

export function OfficeInvoicePage() {
  const { t } = useI18n();
  const { invoiceId } = useParams();
  const load = useCallback(() => billing.invoice(invoiceId!), [invoiceId]);
  const { data, error } = useLoad(load);
  return (
    <>
      <p className="no-print">
        <Link to="/office/invoices">{t("invoices.back")}</Link>
      </p>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data && (
        <>
          <button type="button" className="no-print" onClick={() => window.print()}>
            {t("invoice.print")}
          </button>
          {/* The office reads Czech, whatever the family's language. */}
          <Document invoice={data} language="cs" />
        </>
      )}
    </>
  );
}
