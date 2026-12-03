/** An invoice as a printable page, and the lines it shares with the preview. */
import type { InvoiceDocument, Line } from "../../api/billing";
import { formatDate, formatMoney, today } from "../../components/format";
import { translate, type Language, type MessageKey } from "../../i18n";

export function lineText(line: Line, language: Language): string {
  const t = (key: MessageKey, params?: Record<string, unknown>) => translate(language, key, params);
  const course = language === "cs" ? line.course_name_cs : line.course_name_en;
  if (line.kind === "discount")
    return t(line.amount < 0 ? "invoice.line.discount" : "invoice.line.discountBack", { name: line.student_name });
  if (line.kind === "money_back")
    return t("invoice.line.moneyBack", {
      name: line.student_name,
      course,
      date: formatDate(line.lesson_date!, language),
    });
  if (line.kind === "rent" || line.kind === "deposit")
    return t(`invoice.line.${line.kind}`, { name: line.student_name, instrument: course });
  const part =
    line.lessons_billable !== null && line.lessons_billable !== line.lessons_total
      ? ` (${t("invoice.line.part", { billable: line.lessons_billable, total: line.lessons_total })})`
      : "";
  return `${line.student_name}: ${course}${part}`;
}

export function Lines({ lines, total, language }: { lines: Line[]; total: number; language: Language }) {
  const t = (key: MessageKey) => translate(language, key);
  return (
    <table className="lines">
      <thead>
        <tr>
          <th>{t("invoice.item")}</th>
          <th className="amount">{t("invoice.amount")}</th>
        </tr>
      </thead>
      <tbody>
        {lines.map((line, index) => (
          <tr key={index}>
            <td>{lineText(line, language)}</td>
            <td className="amount">{formatMoney(line.amount, language)}</td>
          </tr>
        ))}
        <tr>
          <th>{t("invoice.total")}</th>
          <th className="amount">{formatMoney(total, language)}</th>
        </tr>
      </tbody>
    </table>
  );
}

/** Where the invoice stands today, in words. */
export function stateKey(invoice: { state: "paid" | "unpaid"; due_on: string }): MessageKey {
  if (invoice.state === "paid") return "invoice.state.paid";
  return invoice.due_on < today() ? "invoice.state.overdue" : "invoice.state.unpaid";
}

/** What was received beyond the total, counted in whole haléře; null when nothing was. */
export function overpaid(invoice: { paid: string; total: number }): string | null {
  const over = BigInt(invoice.paid.replace(".", "")) - BigInt(invoice.total) * BigInt(100);
  if (over <= BigInt(0)) return null;
  const digits = String(over).padStart(3, "0");
  return `${digits.slice(0, -2)}.${digits.slice(-2)}`;
}

/** In `language` whatever the screen around it is in. */
export function Document({ invoice, language }: { invoice: InvoiceDocument; language: Language }) {
  const t = (key: MessageKey, params?: Record<string, unknown>) => translate(language, key, params);
  const fields: [MessageKey, string][] = [
    ["invoice.issued", formatDate(invoice.issued_on, language)],
    ["invoice.due", formatDate(invoice.due_on, language)],
    ["invoice.term", language === "cs" ? invoice.term_name_cs : invoice.term_name_en],
  ];
  const payment: [MessageKey, string][] = [
    ["invoice.account", `${invoice.account_number} (${invoice.account_name})`],
    ["invoice.symbol", invoice.variable_symbol],
    ["invoice.due", formatDate(invoice.due_on, language)],
  ];
  const partly = invoice.state === "unpaid" && invoice.outstanding !== `${invoice.total}.00`;
  const over = overpaid(invoice);
  return (
    <article className="invoice" lang={language} aria-label={t("invoice.title", { number: invoice.number })}>
      <h1>{t("invoice.title", { number: invoice.number })}</h1>
      <p>
        <strong>{invoice.account_name}</strong>
        {invoice.school_address && (
          <>
            <br />
            {invoice.school_address}
          </>
        )}
        {invoice.school_company_id && (
          <>
            <br />
            {t("invoice.companyId", { id: invoice.school_company_id })}
          </>
        )}
      </p>
      <p>
        {t("invoice.to")}: {invoice.family_name}
        {invoice.parent_name !== invoice.family_name && `, ${invoice.parent_name}`}
        {invoice.address && `, ${invoice.address}`}
      </p>
      <dl>
        {fields.map(([key, value]) => (
          <div key={key}>
            <dt>{t(key)}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <Lines lines={invoice.lines} total={invoice.total} language={language} />
      <p>
        <strong>{t(stateKey(invoice))}</strong>
        {partly && ` — ${t("invoice.outstanding", { amount: formatMoney(invoice.outstanding, language) })}`}
        {over && ` — ${t("invoice.overpaid", { amount: formatMoney(over, language) })}`}
      </p>
      {/* Money back may cover it all: then there is nothing to say how to pay. */}
      {invoice.total !== 0 && (
        <>
          <h2>{t("invoice.payment")}</h2>
          <dl>
            {payment.map(([key, value]) => (
              <div key={key}>
                <dt>{t(key)}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
    </article>
  );
}
