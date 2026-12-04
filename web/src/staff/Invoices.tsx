// Term invoices: drafts, sending, cancelling and money back by hand.
import { useState } from "react";
import { api } from "../api";
import { Act, Form, Table, useData } from "../ui";
import { day, options } from "./common";
import { billingTerms, type Term } from "./Instruments";

export interface Invoice {
  id: string; number: string | null; status: string; kind: string; term_id: string; total: number;
  issued_on: string | null; due_on: string | null; paid_on: string | null; correction_number: string | null;
  customer: { name: string }; lines: { text_cs: string; amount: number }[];
}
export const STATUS: Record<string, string> = { draft: "návrh", issued: "vystavená", paid: "zaplacená", cancelled: "stornovaná" };
export const czk = (n: number) => `${n.toLocaleString("cs-CZ")} Kč`;

export function Invoices() {
  const [terms] = useData<Term[]>("billing/terms");
  const [term, setTerm] = useState("");
  const [items, reload] = useData<Invoice[]>(term ? `billing/invoices?term_id=${term}` : "billing/invoices");
  const [families] = useData<{ id: string; name: string }[]>("billing/families");
  const [note, setNote] = useState("");
  const pdf = (i: Invoice, correction = false) =>
    <a href={`/api/billing/invoices/${i.id}/pdf?lang=cs&correction=${correction}`} target="_blank" rel="noreferrer">{correction ? "opravný doklad" : "PDF"}</a>;
  return (
    <section>
      <h1>Faktury</h1>
      <label>
        Pololetí{" "}
        <select value={term} onChange={(e) => { setTerm(e.target.value); setNote(""); }}>
          <option value="">všechna</option>
          {billingTerms(terms).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>
      {term && (
        <p>
          <Act label="Připravit návrhy" done={reload} run={async () => {
            const result = await api<{ drafts: number; problems: string[] }>("POST", "billing/invoices/drafts", { term_id: term });
            setNote([`Návrhů: ${result.drafts}.`, ...result.problems].join(" "));
          }} />
          <Act label="Odeslat všechny návrhy" done={reload} run={async () => {
            const result = await api<{ sent: number }>("POST", "billing/invoices/send", { term_id: term });
            setNote(`Odesláno: ${result.sent}.`);
          }} />
        </p>
      )}
      {note && <p role="status">{note}</p>}
      <Table
        head={["Číslo", "Rodina", "Částka", "Splatnost", "Stav", "Položky", ""]}
        rows={items?.map((i) => [i.number ?? "—", i.customer.name, czk(i.total), i.due_on ? day(i.due_on) : "",
          `${STATUS[i.status]}${i.correction_number ? ` (${i.correction_number})` : ""}`,
          <details key="d"><summary>{i.lines.length}</summary>{i.lines.map((l, n) => <div key={n}>{l.text_cs}: {czk(l.amount)}</div>)}</details>,
          <span key="x">
            {pdf(i)} {i.correction_number && pdf(i, true)}
            {i.status === "draft" && <>
              <Act label="Odeslat" done={reload} run={() => api("POST", "billing/invoices/send", { term_id: i.term_id, ids: [i.id] })} />
              <Act label="Smazat návrh" done={reload} run={() => api("DELETE", `billing/invoices/${i.id}`)} />
            </>}
            {(i.status === "issued" || i.status === "paid") &&
              <Act label="Stornovat" done={reload} run={async () => {
                if (window.confirm(`Opravdu stornovat fakturu ${i.number}?`)) await api("POST", `billing/invoices/${i.id}/cancel`);
              }} />}
          </span>])}
      />
      <h2>Vratka ručně (odečte se od další faktury)</h2>
      <Form
        fields={[
          { name: "family_id", label: "Rodina", type: "select", options: options(families, (f) => f.name) },
          { name: "amount", label: "Částka v Kč", type: "number" },
          { name: "reason", label: "Důvod (bude na faktuře)" },
        ]}
        submit="Přidat vratku" onSubmit={(v) => api("POST", "billing/credits", v)}
      />
    </section>
  );
}
