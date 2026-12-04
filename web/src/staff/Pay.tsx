// Teachers' rates, closing a month and the file for the accountant.
import { useState } from "react";
import { api } from "../api";
import { Act, Form, Table, useData } from "../ui";
import { day, options } from "./common";
import { czk } from "./Invoices";

interface Rate { teacher_id: string; teacher: string; individual: number | null; group: number | null }
interface Month {
  closed_on: string | null;
  unmarked: { id: string; date: string; start: string; course: string; teacher: string }[];
  rows: { teacher_id: string; teacher: string; individual_hours: number; group_hours: number; pay: number | null }[];
}

export function lastMonth(): string {
  const d = new Date();
  d.setDate(0);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

export function Pay({ director }: { director: boolean }) {
  const [month, setMonth] = useState(lastMonth);
  const [data, reload] = useData<Month>(month ? `billing/months/${month}` : null);
  const [rates, reloadRates] = useData<Rate[]>("billing/rates");
  return (
    <section>
      <h1>Odměny učitelů</h1>
      <label>Měsíc <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} /></label>
      {data?.closed_on && <p role="status">Měsíc uzavřen {day(data.closed_on)}. <a href={`/api/billing/months/${month}/csv`}>Stáhnout soubor pro účetní</a></p>}
      {data && !data.closed_on && (
        <p><Act label="Uzavřít měsíc" done={reload} run={async () => {
          if (window.confirm(`Uzavřít ${month}? Uzavřený měsíc už nejde změnit.`)) await api("POST", `billing/months/${month}/close`);
        }} /></p>
      )}
      <Table
        head={["Učitel", "Hodiny individuální", "Hodiny skupinové", "Odměna"]}
        rows={data?.rows.map((r) => [r.teacher, r.individual_hours, r.group_hours, r.pay === null ? "chybí sazba" : czk(r.pay)])}
      />
      {data && data.unmarked.length > 0 && <>
        <h2>Neoznačené lekce</h2>
        <Table head={["Datum", "Čas", "Kurz", "Učitel"]} rows={data.unmarked.map((x) => [day(x.date), x.start, x.course, x.teacher])} />
      </>}
      <h2>Hodinové sazby (Kč)</h2>
      <Table head={["Učitel", "Individuální", "Skupinová"]} rows={rates?.map((r) => [r.teacher, r.individual ?? "—", r.group ?? "—"])} />
      {director && (
        <Form
          fields={[
            { name: "teacher_id", label: "Učitel", type: "select", options: options(rates?.map((r) => ({ id: r.teacher_id, name: r.teacher })), (t) => t.name) },
            { name: "individual", label: "Individuální hodina", type: "number" },
            { name: "group", label: "Skupinová hodina", type: "number" },
          ]}
          submit="Uložit sazby" done={() => { reloadRates(); reload(); }}
          onSubmit={(v) => api("PUT", `billing/rates/${v.teacher_id}`, { individual: v.individual, group: v.group })}
        />
      )}
    </section>
  );
}
