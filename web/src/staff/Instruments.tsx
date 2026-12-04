// The instrument register and rentals.
import { api } from "../api";
import { Act, Form, Table, useData, type Field } from "../ui";
import { day, options } from "./common";

const KINDS: [string, string][] = [["violin", "housle"], ["cello", "violoncello"], ["flute", "flétna"], ["guitar", "kytara"]];
const kindName = (k: string) => KINDS.find((x) => x[0] === k)?.[1] ?? k;

interface Instrument { id: string; number: string; kind: string; size: string; condition: string; in_repair: boolean; rental: { student: string } | null }
interface Rental { id: string; number: string; kind: string; student: string; term_id: string; start_date: string; returned_on: string | null; return_good: boolean | null; deposit_returned_on: string | null }
export interface Term { id: string; year_name: string; number: number; start: string; end: string }
export const billingTerms = (terms: Term[] | undefined) => options(terms, (t) => `${t.year_name}, ${t.number}. pololetí`);

export function Instruments() {
  const [items, reload] = useData<Instrument[]>("billing/instruments");
  const [rentals, reloadRentals] = useData<Rental[]>("billing/rentals");
  const [students] = useData<{ id: string; name: string }[]>("billing/students");
  const [terms] = useData<Term[]>("billing/terms");
  const both = () => { reload(); reloadRentals(); };
  const fields: Field[] = [
    { name: "number", label: "Číslo" },
    { name: "kind", label: "Druh", type: "select", options: KINDS },
    { name: "size", label: "Velikost (u houslí 1/4, 1/2, 3/4, 4/4)", optional: true },
    { name: "condition", label: "Stav", optional: true },
    { name: "in_repair", label: "V opravě", type: "checkbox" },
  ];
  const body = (v: Record<string, unknown>) => ({ ...v, size: v.size ?? "", condition: v.condition ?? "" });
  return (
    <section>
      <h1>Nástroje a půjčovné</h1>
      <h2>Půjčky</h2>
      <Table
        head={["Nástroj", "Žák", "Od", "Vráceno", "Kauce vrácena", ""]}
        rows={rentals?.map((r) => [`${r.number} ${kindName(r.kind)}`, r.student, day(r.start_date),
          r.returned_on ? `${day(r.returned_on)} (${r.return_good ? "v pořádku" : "poškozený"})` : "",
          r.deposit_returned_on ? day(r.deposit_returned_on) : "",
          <span key="x">
            {!r.returned_on && <>
              <Act label="Vrácen v pořádku" done={both} run={() => api("POST", `billing/rentals/${r.id}/return`, { good: true })} />
              <Act label="Vrácen poškozený" done={both} run={() => api("POST", `billing/rentals/${r.id}/return`, { good: false, in_repair: true })} />
              <select aria-label="Prodloužit" value="" onChange={(e) => e.target.value && api("POST", `billing/rentals/${r.id}/renew`, { term_id: e.target.value }).then(both)}>
                <option value="">prodloužit na…</option>
                {billingTerms(terms).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
              </select>
            </>}
            {r.return_good && !r.deposit_returned_on &&
              <Act label="Kauce vrácena (2 000 Kč)" done={both} run={() => api("POST", `billing/rentals/${r.id}/deposit-returned`)} />}
          </span>])}
      />
      <h2>Půjčit nástroj (900 Kč za pololetí, kauce 2 000 Kč)</h2>
      <Form
        fields={[
          { name: "instrument_id", label: "Nástroj", type: "select", options: options(items?.filter((i) => !i.rental && !i.in_repair), (i) => `${i.number} ${kindName(i.kind)} ${i.size}`) },
          { name: "student_id", label: "Žák", type: "select", options: options(students, (s) => s.name) },
          { name: "term_id", label: "Pololetí", type: "select", options: billingTerms(terms) },
        ]}
        submit="Půjčit" done={both} onSubmit={(v) => api("POST", "billing/rentals", v)}
      />
      <h2>Evidence</h2>
      <Table
        head={["Číslo", "Druh", "Velikost", "Stav", "Teď", ""]}
        rows={items?.map((i) => [i.number, kindName(i.kind), i.size, i.condition,
          i.in_repair ? "v opravě" : i.rental ? `půjčen: ${i.rental.student}` : "volný",
          <Act key="x" label={i.in_repair ? "Opraven" : "Do opravy"} done={reload}
            run={() => api("PUT", `billing/instruments/${i.id}`, { number: i.number, kind: i.kind, size: i.size, condition: i.condition, in_repair: !i.in_repair })} />])}
      />
      <h2>Nový nástroj</h2>
      <Form fields={fields} submit="Přidat" done={reload} onSubmit={(v) => api("POST", "billing/instruments", body(v))} />
    </section>
  );
}
