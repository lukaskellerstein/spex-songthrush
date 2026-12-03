import { useState } from "react";
import { api } from "../../api";
import { date, money } from "../../i18n";
import { Card, Form, Loading, Table, Toggle, useAction, useLoad } from "../../ui";

const invoiceRows = (rows: any[]) => rows.map((i) => [
  i.number, i.family_name, i.family_email, date(i.issued), date(i.due), money(i.total),
  i.paid_on ? `zaplaceno ${date(i.paid_on)}` : `zbývá ${money(i.outstanding)}`,
]);
const HEAD = ["Číslo", "Rodina", "E-mail", "Vystaveno", "Splatnost", "Částka", "Stav"];

export function Invoices() {
  const act = useAction();
  const terms = useLoad<any[]>("billing/terms");
  const [term, setTerm] = useState("");
  const [q, setQ] = useState("");
  const preview = useLoad<any[]>(term ? `billing/preview?term_id=${term}` : null);
  const invoices = useLoad<any[]>(`billing/invoices?q=${encodeURIComponent(q)}`);
  const chosen = terms.data?.find((x) => x.id === term);
  const suggested = chosen && new Date(new Date(chosen.starts + "T12:00:00").getTime() - 14 * 864e5).toISOString().slice(0, 10);
  return (
    <>
      <Card title="Rozeslat faktury">
        <select value={term} onChange={(e) => setTerm(e.target.value)}>
          <option value="">vyberte pololetí</option>
          {terms.data?.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
        </select>
        {chosen && <p>Faktury se posílají dva týdny před začátkem, tedy kolem {date(suggested)}. Další stisk vyfakturuje jen to, co přibylo.</p>}
        {term && preview.data && (
          <>
            <Table head={["Rodina", "Položky", "Celkem"]} rows={preview.data.map((p) => [p.family_name,
              <ul>{p.lines.map((l: any, i: number) => <li key={i}>{l.text}: {money(l.amount)}</li>)}</ul>, money(p.total)])} />
            {preview.data.length > 0 && (
              <button onClick={() => confirm(`Vystavit a odeslat ${preview.data!.length} faktur? Nelze vzít zpět.`) &&
                act(async () => { await api("billing/send", "POST", { term_id: term }); preview.reload(); invoices.reload(); })}>
                Vystavit a odeslat ({preview.data.length})
              </button>
            )}
          </>
        )}
      </Card>
      <Card title="Faktury">
        <input placeholder="Hledat rodinu nebo číslo" value={q} onChange={(e) => setQ(e.target.value)} />
        {invoices.data ? <Table head={HEAD} rows={invoiceRows(invoices.data)} /> : <Loading />}
      </Card>
    </>
  );
}

export function Payments() {
  const act = useAction();
  const unmatched = useLoad<any[]>("billing/payments/unmatched");
  const unpaid = useLoad<any[]>("billing/unpaid");
  const refunds = useLoad<any[]>("billing/refunds");
  const reload = () => { unmatched.reload(); unpaid.reload(); };

  async function load(file: File) {
    const bytes = await file.arrayBuffer();
    let content: string;
    try {
      content = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch {
      content = new TextDecoder("windows-1250").decode(bytes);
    }
    await act(async () => {
      const r = await api("billing/bank-import", "POST", { content });
      alert(`Spárováno: ${r.matched}, k ručnímu zpracování: ${r.unmatched}, už dříve načtené: ${r.duplicates}`);
      reload();
    });
  }

  return (
    <>
      <Card title="Načíst výpis z banky">
        <input type="file" accept=".csv,.txt" onChange={(e) => { const f = e.target.files?.[0]; if (f) void load(f); e.target.value = ""; }} />
      </Card>
      <Card title="Platby k ručnímu zpracování">
        {!unmatched.data ? <Loading /> : <Table head={["Datum", "Částka", "VS", "Od", "Zpráva", ""]} rows={unmatched.data.map((p) => [
          date(p.date), `${p.amount} ${p.currency}`, p.vs, p.account_name, p.message,
          <div className="row" key={p.id}>
            <Form inline submit="Přiřadit" fields={[{ name: "number", label: "Faktura (2026-0001)" }]}
              onSubmit={(v) => act(async () => { await api(`billing/payments/${p.id}/assign`, "POST", v); reload(); })} />
            <Toggle label="Vyřadit">{() => (
              <Form inline submit="Vyřadit" fields={[{ name: "note", label: "Důvod (např. vráceno)" }]}
                onSubmit={(v) => act(async () => { await api(`billing/payments/${p.id}/dismiss`, "POST", v); reload(); })} />
            )}</Toggle>
          </div>,
        ])} />}
      </Card>
      <Card title="Neplatiči (30 dní po splatnosti)">
        {unpaid.data ? <Table head={HEAD} rows={invoiceRows(unpaid.data)} /> : <Loading />}
      </Card>
      <Card title="Peníze k vrácení">
        <p>Odečtou se na příští faktuře rodiny. Rodině, která už nepokračuje, je pošlete převodem a označte.</p>
        {refunds.data && <Table head={["Rodina", "Lekce", "Částka", "Pokračuje", ""]} rows={refunds.data.map((r) => [
          r.family_name, date(r.date), r.amount == null ? "?" : money(r.amount), r.continues ? "ano" : "NE",
          <button className="secondary" onClick={() => confirm("Peníze jste poslali převodem?") &&
            act(async () => { await api(`billing/refunds/${r.lesson_id}/${r.enrolment_id}/paid`, "POST"); refunds.reload(); })}>Vráceno ručně</button>,
        ])} />}
      </Card>
    </>
  );
}

const KINDS: [string, string][] = [["violin", "housle"], ["cello", "violoncello"], ["flute", "flétna"], ["guitar", "kytara"]];

export function Instruments() {
  const act = useAction();
  const items = useLoad<any[]>("billing/instruments");
  const rentals = useLoad<any[]>("billing/rentals");
  const students = useLoad<any[]>("billing/students");
  const terms = useLoad<any[]>("billing/terms");
  const reload = () => { items.reload(); rentals.reload(); };
  const kind = (k: string) => KINDS.find(([v]) => v === k)?.[1] ?? k;
  const post = (path: string, body?: object) => act(async () => { await api(path, "POST", body); reload(); });
  if (!items.data || !rentals.data) return <Loading />;
  return (
    <>
      <Card title="Půjčit nástroj">
        <p>Výměna velikosti: nejdřív zapište vrácení, potom půjčte nový nástroj. Nájem ani záloha se pak neúčtují znovu.</p>
        <Form reset submit="Půjčit" fields={[
          { name: "instrument_id", label: "Nástroj", type: "select", options: items.data.filter((i) => i.status === "available").map((i) => [i.id, `${i.number} ${kind(i.kind)} ${i.size}`]) },
          { name: "student_id", label: "Student", type: "select", options: students.data?.map((s) => [s.id, `${s.name} (${s.family_name})`]) },
          { name: "term_id", label: "Od pololetí", type: "select", options: terms.data?.map((x) => [x.id, x.label]) },
        ]} onSubmit={(v) => post("billing/rentals", v)} />
      </Card>
      <Card title="Výpůjčky">
        <Table head={["Nástroj", "Student", "Od", "Vráceno", "Stav při vrácení", ""]} rows={rentals.data.map((r) => [
          r.number, r.student_name, date(r.started), date(r.returned_on), r.return_condition,
          !r.returned_on ? (
            <Toggle label="Vrátil">{() => (
              <Form submit="Zapsat vrácení" fields={[
                { name: "condition", label: "Stav nástroje" },
                { name: "good", label: "v pořádku (vrátit zálohu)", type: "checkbox", initial: true },
                { name: "repair", label: "jde do opravy", type: "checkbox" },
              ]} onSubmit={(v) => post(`billing/rentals/${r.id}/return`, v)} />
            )}</Toggle>
          ) : r.deposit_due ? (
            <button onClick={() => confirm("Zálohu jste poslali zpět?") && post(`billing/rentals/${r.id}/deposit-returned`)}>Záloha vrácena</button>
          ) : r.deposit_returned_on ? `záloha vrácena ${date(r.deposit_returned_on)}` : "",
        ])} />
      </Card>
      <Card title="Naše nástroje">
        <Table head={["Číslo", "Druh", "Velikost", "Stav", "Poznámka", ""]} rows={items.data.map((i) => [
          i.number, kind(i.kind), i.size, i.status === "available" ? "volný" : i.status === "rented" ? `půjčen: ${i.rented_to}` : "v opravě", i.condition,
          i.status !== "rented" && <button className="secondary" onClick={() => post(`billing/instruments/${i.id}/repair`, { in_repair: i.status !== "repair" })}>{i.status === "repair" ? "Opraven" : "Do opravy"}</button>,
        ])} />
        <Form inline reset submit="Přidat nástroj" fields={[
          { name: "number", label: "Číslo" }, { name: "kind", label: "Druh", type: "select", options: KINDS },
          { name: "size", label: "Velikost", optional: true },
        ]} onSubmit={(v) => post("billing/instruments", v)} />
      </Card>
    </>
  );
}

export function Payroll() {
  const act = useAction();
  const last = new Date(new Date().getFullYear(), new Date().getMonth() - 1, 15);
  const [period, setPeriod] = useState(`${last.getFullYear()}-${String(last.getMonth() + 1).padStart(2, "0")}`);
  const [year, month] = period.split("-").map(Number);
  const { data, reload } = useLoad<any>(period ? `billing/payroll?year=${year}&month=${month}` : null);
  return (
    <Card title="Uzávěrka měsíce">
      <input type="month" value={period} onChange={(e) => setPeriod(e.target.value)} />
      {!data ? <Loading /> : (
        <>
          <p>{data.closed ? "Měsíc je uzavřený a už se nezmění." : data.unmarked ? `Neoznačených lekcí: ${data.unmarked}. Nejdřív je musí učitelé označit.` : "Všechny lekce jsou označené."}</p>
          {data.unmarked > 0 && (
            <Table head={["Neoznačená lekce", "Učitel"]} rows={data.unmarked_lessons.map((x: any) => [date(x.date), x.teacher])} />
          )}
          <Table head={["Učitel", "Individuální h", "Skupinové h", "Sazby", "Odměna"]} rows={data.rows.map((r: any) => [
            r.teacher, (r.individual_minutes / 60).toFixed(2), (r.group_minutes / 60).toFixed(2),
            r.individual_rate == null ? "chybí sazba" : `${r.individual_rate} / ${r.group_rate}`, r.pay == null ? "?" : money(r.pay),
          ])} />
          {data.closed ? (
            <a className="button" href={`/api/billing/payroll/file?year=${year}&month=${month}`}>Stáhnout soubor pro účetní</a>
          ) : (
            <button onClick={() => confirm("Uzavřít měsíc? Pak už ho nelze změnit.") && act(async () => { await api("billing/payroll/close", "POST", { year, month }); reload(); })}>Uzavřít měsíc</button>
          )}
        </>
      )}
    </Card>
  );
}
