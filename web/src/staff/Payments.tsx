// Bank statement, rows to sort, unpaid invoices and money to send back.
import { useState } from "react";
import { api } from "../api";
import { Act, Table, useData, useErrorText } from "../ui";
import { day } from "./common";
import { czk, type Invoice } from "./Invoices";

interface BankRow { id: string; date: string; amount: number; currency: string; variable_symbol: string; account_name: string; message: string; reason: string }
interface PayBack { id: string; family_name: string; amount: number; reason: string; created_on: string; paid_on: string | null; paid_by: string }
const REASONS: Record<string, string> = {
  no_symbol: "bez symbolu", unknown_symbol: "neznámý symbol", wrong_amount: "jiná částka",
  already_paid: "už zaplaceno", cancelled: "faktura stornovaná", not_czk: "jiná měna", outgoing: "odchozí platba",
};

function Sort({ item, invoices, done }: { item: BankRow; invoices: Invoice[]; done: () => void }) {
  const [invoice, setInvoice] = useState("");
  const [settle, setSettle] = useState(false);
  const [note, setNote] = useState("");
  return (
    <>
      <select aria-label="Faktura" value={invoice} onChange={(e) => setInvoice(e.target.value)}>
        <option value="">faktura…</option>
        {invoices.map((i) => <option key={i.id} value={i.id}>{i.number} {i.customer.name} {czk(i.total)}</option>)}
      </select>
      <label className="check"><input type="checkbox" checked={settle} onChange={(e) => setSettle(e.target.checked)} /> uznat jako zaplacenou i při menší částce</label>
      <Act label="Přiřadit" done={done} run={() => api("POST", `billing/bank/${item.id}/assign`, { invoice_id: invoice, settle })} />
      <input aria-label="Poznámka" placeholder="poznámka" value={note} onChange={(e) => setNote(e.target.value)} />
      <Act label="Uzavřít" done={done} run={() => api("POST", `billing/bank/${item.id}/close`, { note })} />
    </>
  );
}

export function Payments() {
  const [rows, reloadRows] = useData<BankRow[]>("billing/bank/open");
  const [issued, reloadIssued] = useData<Invoice[]>("billing/invoices?status=issued");
  const [unpaid, reloadUnpaid] = useData<(Invoice & { received: number })[]>("billing/unpaid");
  const [backs, reloadBacks] = useData<PayBack[]>("billing/pay-backs");
  const [note, setNote] = useState("");
  const errorText = useErrorText();
  const all = () => { reloadRows(); reloadIssued(); reloadUnpaid(); reloadBacks(); };

  async function load(file: File) {
    try {
      const r = await api<{ paid: number; to_sort: number; seen_before: number }>("POST", "billing/bank/import", { content: await file.text() });
      setNote(`Zaplaceno: ${r.paid}, k ručnímu zpracování: ${r.to_sort}, už nahráno dříve: ${r.seen_before}.`);
      all();
    } catch (error) {
      setNote(errorText(error));
    }
  }

  return (
    <section>
      <h1>Platby</h1>
      <h2>Nahrát výpis z banky</h2>
      <input type="file" accept=".csv,.txt" aria-label="Výpis z banky"
        onChange={(e) => { const file = e.target.files?.[0]; if (file) void load(file); e.target.value = ""; }} />
      {note && <p role="status">{note}</p>}
      <h2>K ručnímu zpracování</h2>
      <Table
        head={["Datum", "Částka", "Symbol", "Od koho", "Zpráva", "Proč", ""]}
        rows={rows?.map((r) => [day(r.date), `${r.amount} ${r.currency}`, r.variable_symbol, r.account_name, r.message, REASONS[r.reason] ?? r.reason,
          <Sort key="x" item={r} invoices={issued ?? []} done={all} />])}
      />
      <h2>Neplatiči (30 dní po splatnosti)</h2>
      <Table
        head={["Faktura", "Rodina", "Částka", "Přišlo", "Splatnost"]}
        rows={unpaid?.map((i) => [i.number, i.customer.name, czk(i.total), czk(i.received), i.due_on ? day(i.due_on) : ""])}
      />
      <h2>Vrátit rodinám</h2>
      <Table
        head={["Rodina", "Částka", "Důvod", "Vzniklo", "Odesláno"]}
        rows={backs?.map((b) => [b.family_name, czk(b.amount), b.reason, day(b.created_on),
          b.paid_on ? `${day(b.paid_on)} (${b.paid_by})` : <Act key="x" label="Odesláno z banky" done={reloadBacks} run={() => api("POST", `billing/pay-backs/${b.id}/paid`)} />])}
      />
    </section>
  );
}
