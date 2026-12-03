import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Form, Section, Table, type Values } from "../../../components/ui";
import type { Invoice, Line } from "./types";

type Terms = { terms: { id: string; year_label: string; number: number }[] };
type Preview = { invoices: { family_id: string; family: string; charged: number; credit: number; lines: Line[] }[] };

function Run() {
  const { t } = useTranslation();
  const [termId, setTermId] = useState("");
  const catalog = useGet<Terms>("billing", "/catalog");
  const preview = useSend(() => api<Preview>("billing", "/invoice-runs/preview", { body: { term_id: termId } }));
  const send = useSend(() => api<{ numbers: string[] }>("billing", "/invoice-runs", { body: { term_id: termId } }), () => preview.reset());
  return (
    <Section title={t("billing.run")}>
      <label>
        {t("timetable.term")}
        <select name="term" value={termId} onChange={(e) => { setTermId(e.target.value); preview.reset(); send.reset(); }}>
          <option value="">—</option>
          {catalog.data?.terms.map((x) => <option key={x.id} value={x.id}>{x.year_label} / {x.number}</option>)}
        </select>
      </label>
      <button type="button" disabled={!termId || preview.isPending} onClick={() => preview.mutate()}>{t("billing.preview")}</button>
      <ErrorText error={preview.error ?? send.error} />
      {preview.data && (
        <>
          <Table rows={preview.data.invoices} columns={[
            [t("billing.family"), (i) => i.family],
            [t("billing.lines"), (i) => <ul>{i.lines.map((l, n) => <li key={n}>{l.instrument ? `${t(`billing.${l.kind}`)}: ${l.instrument}` : `${l.student}: ${l.course_cs}`} {l.amount} Kč</li>)}</ul>],
            [t("billing.charged"), (i) => `${i.charged} Kč`],
            [t("billing.credit"), (i) => `${i.credit} Kč`],
          ]} />
          {preview.data.invoices.length > 0 && <button type="button" disabled={send.isPending} onClick={() => window.confirm(t("billing.reallySend", { count: preview.data.invoices.length })) && send.mutate()}>{t("billing.send")}</button>}
        </>
      )}
      {send.data && <p role="status">{t("billing.sent", { count: send.data.numbers.length })}</p>}
    </Section>
  );
}

function Correct({ invoice, close }: { invoice: Invoice; close: () => void }) {
  const { t } = useTranslation();
  const credit = useGet<{ balance: number }>("billing", `/families/${invoice.family_id}/credit`);
  const note = useSend(
    (v: Values) => api("billing", `/invoices/${invoice.id}/credit-notes`, { body: { reason: v.reason, amount: v.amount ? Number(v.amount) : null, enrolment_id: v.enrolment_id || null } }),
    close,
  );
  const repay = useSend((v: Values) => api("billing", `/families/${invoice.family_id}/repayments`, { body: { note: v.note, amount: Number(v.amount) } }), close);
  const courses = invoice.lines.filter((l) => l.enrolment_id).map((l): [string, string] => [l.enrolment_id!, `${l.student}: ${l.course_cs}`]);
  return (
    <Section title={t("billing.correct", { number: invoice.number })}>
      <p className="muted">{t("billing.correctExplain")}</p>
      <Form fields={[
        { name: "enrolment_id", label: t("billing.enrolment"), type: "select", options: courses, required: false },
        { name: "amount", label: t("prices.amount"), type: "number", required: false },
        { name: "reason", label: t("billing.reason") },
      ]} submit={t("billing.creditNote")} onSubmit={(v) => { if (window.confirm(t("billing.reallyCorrect", { number: invoice.number }))) note.mutate(v); }} error={note.error} />
      <p>{t("billing.familyCredit", { amount: credit.data?.balance ?? 0 })}</p>
      {(credit.data?.balance ?? 0) > 0 && (
        <Form fields={[
          { name: "amount", label: t("prices.amount"), type: "number" },
          { name: "note", label: t("billing.note") },
        ]} submit={t("billing.repay")} onSubmit={(v) => { if (window.confirm(t("billing.reallyRepay", { amount: v.amount }))) repay.mutate(v); }} error={repay.error} />
      )}
      <button type="button" className="secondary" onClick={close}>{t("common.cancel")}</button>
    </Section>
  );
}

type Row = { id: string; day: string; amount: string; currency: string; symbol: string; account_name: string; message: string; reason: string };

function Statements() {
  const { t } = useTranslation();
  const rows = useGet<Row[]>("billing", "/statement-rows");
  const [invoice, setInvoice] = useState<Record<string, string>>({});
  const [note, setNote] = useState<Record<string, string>>({});
  const load = useSend((file: File) => api<{ matched: number; to_sort: number; known: number; outgoing_ignored: number }>("billing", "/statements", { file }));
  const resolve = useSend(({ id, action }: { id: string; action: string }) =>
    api("billing", `/statement-rows/${id}/resolve`, { body: { action, invoice_number: invoice[id], note: note[id] ?? "" } }),
  );
  return (
    <>
      <Section title={t("billing.statement")}>
        <label>
          {t("billing.file")}
          <input type="file" name="statement" accept=".csv,text/csv" onChange={(e) => { const file = e.target.files?.[0]; if (file) load.mutate(file); e.target.value = ""; }} />
        </label>
        {load.data && <p role="status">{t("billing.loaded", load.data)}</p>}
        <ErrorText error={load.error} />
      </Section>
      <Section title={t("billing.toSort")}>
        <Table rows={rows.data} columns={[
          [t("setup.day"), (r) => r.day],
          [t("prices.amount"), (r) => `${r.amount} ${r.currency}`],
          [t("billing.symbol"), (r) => r.symbol],
          [t("billing.payer"), (r) => `${r.account_name} ${r.message}`],
          [t("billing.why"), (r) => t(`errors.${r.reason}`)],
          ["", (r) => (
            <div className="fields">
              <input aria-label={t("billing.invoiceNumber")} placeholder={t("billing.invoiceNumber")} value={invoice[r.id] ?? ""} onChange={(e) => setInvoice({ ...invoice, [r.id]: e.target.value })} />
              <input aria-label={t("billing.note")} placeholder={t("billing.note")} value={note[r.id] ?? ""} onChange={(e) => setNote({ ...note, [r.id]: e.target.value })} />
              {["assign", "repaid", "dismiss"].map((action) => <button type="button" className="link" key={action} onClick={() => window.confirm(t("billing.reallyResolve", { action: t(`billing.${action}`) })) && resolve.mutate({ id: r.id, action })}>{t(`billing.${action}`)}</button>)}
            </div>
          )],
        ]} />
        <ErrorText error={resolve.error ?? rows.error} />
      </Section>
    </>
  );
}

export function Billing() {
  const { t } = useTranslation();
  const invoices = useGet<Invoice[]>("billing", "/invoices");
  const unpaid = useGet<Invoice[]>("billing", "/unpaid");
  const repayable = useGet<{ family_id: string; family: string; amount: number; left_on: string | null }[]>("billing", "/money-to-repay");
  const [chosen, setChosen] = useState<Invoice | null>(null);
  return (
    <>
      <Run />
      <Section title={t("billing.invoices")}>
        <Table rows={invoices.data} columns={[
          [t("billing.number"), (i) => <a href={`/api/billing/invoices/${i.id}/document?lang=cs`} target="_blank" rel="noreferrer">{i.number}</a>],
          [t("billing.family"), (i) => i.family],
          [t("billing.charged"), (i) => `${i.total} Kč`],
          [t("billing.due"), (i) => i.due_on],
          [t("timetable.state"), (i) => (
            <>
              {t(`invoiceStates.${i.state}`)}
              {i.card_failed_at && <div className="error">{t("billing.cardFailed", { when: new Date(i.card_failed_at).toLocaleString("cs") })}</div>}
            </>
          )],
          ["", (i) => <button type="button" className="link" onClick={() => setChosen(i)}>{t("billing.correctShort")}</button>],
        ]} />
        <ErrorText error={invoices.error} />
      </Section>
      {chosen && <Correct key={chosen.id} invoice={chosen} close={() => setChosen(null)} />}
      <Statements />
      <Section title={t("billing.unpaid")}>
        <Table rows={unpaid.data} columns={[
          [t("billing.number"), (i) => i.number],
          [t("billing.family"), (i) => i.family],
          [t("billing.owed"), (i) => `${i.owed} Kč`],
          [t("billing.due"), (i) => i.due_on],
        ]} />
      </Section>
      <Section title={t("billing.toRepay")}>
        <Table rows={repayable.data} columns={[
          [t("billing.family"), (r) => r.family],
          [t("billing.credit"), (r) => `${r.amount} Kč`],
        ]} />
      </Section>
    </>
  );
}
