import { useState } from "react";
import { api } from "../../api";
import { date, money } from "../../i18n";
import { Card, Form, Loading, Table, useAction, useApp, useLoad } from "../../ui";
import { teacherOptions, termOptions } from "./people";

export function Messages() {
  const act = useAction();
  const setup = useLoad<any>("school/setup");
  const log = useLoad<any[]>("messages/log");
  const [audience, setAudience] = useState("school");
  if (!setup.data) return <Loading />;
  const options: [string, string][] = audience === "teacher" ? teacherOptions(setup.data) : setup.data.courses.map((c: any) => [c.id, c.name_cs]);
  return (
    <>
      <Card title="Napsat rodičům">
        <label><span>Komu</span>
          <select value={audience} onChange={(e) => setAudience(e.target.value)}>
            <option value="school">celá škola</option>
            <option value="teacher">rodiče studentů jednoho učitele</option>
            <option value="course">rodiče jednoho kurzu</option>
          </select>
        </label>
        <Form key={audience} reset submit="Odeslat" fields={[
          ...(audience === "school" ? [] : [{ name: "id", label: "Vyberte", type: "select" as const, options }]),
          { name: "subject_cs", label: "Předmět česky" }, { name: "body_cs", label: "Text česky", type: "textarea" },
          { name: "subject_en", label: "Předmět anglicky" }, { name: "body_en", label: "Text anglicky", type: "textarea" },
        ]} onSubmit={async (v) => {
          if (!confirm("Odeslat e-mail?")) return false;
          return act(async () => { const r = await api("messages/bulk", "POST", { ...v, audience }); alert(`Odesláno rodinám: ${r.families}`); log.reload(); });
        }} />
      </Card>
      <Card title="Poslední zprávy">
        {log.data && <Table head={["Kdy", "Komu", "Druh", "Předmět / text", "Odesláno"]} rows={log.data.map((m) => [
          date(m.at), m.to, m.channel, m.subject || m.body, m.sent_at ? "ano" : "čeká"])} />}
      </Card>
    </>
  );
}

/** The director's numbers, from the school and from billing. */
export function Numbers() {
  const setup = useLoad<any>("school/setup");
  const [chosen, setTerm] = useState("");
  const term = chosen || setup.data?.current_term_id || "";
  const school = useLoad<any>(term ? `school/stats?term_id=${term}` : null);
  const billing = useLoad<any>("billing/overview");
  const invoices = useLoad<any[]>("billing/invoices");
  if (!setup.data || !billing.data) return <Loading />;
  return (
    <>
      <Card title="Neuhrazené faktury">
        <p><b>{billing.data.unpaid_count}</b> faktur, dluží se <b>{money(billing.data.unpaid_total)}</b></p>
        <Table head={["Číslo", "Rodina", "Splatnost", "Dluží"]} rows={(invoices.data ?? []).filter((i) => !i.paid_on).map((i) => [i.number, i.family_name, date(i.due), money(i.outstanding)])} />
      </Card>
      <Card title="Studenti a lekce podle kurzů">
        <select value={term} onChange={(e) => setTerm(e.target.value)}>
          {termOptions(setup.data).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        {school.data && <Table head={["Kurz", "Studentů", "Čeká", "Proběhlo", "Omluveno", "Neomluveno", "Zrušeno"]}
          rows={school.data.courses.map((c: any) => [c.name, c.students, c.waiting, c.attended, c.excused, c.not_excused, c.cancelled])} />}
      </Card>
      <Card title="Zaplnění učeben v týdnu">
        {school.data && <Table head={["Budova", "Učebna", "Obsazeno h", "Otevřeno h", "%"]} rows={school.data.rooms.map((r: any) => [
          r.building, r.name, (r.booked_minutes / 60).toFixed(1), (r.open_minutes / 60).toFixed(1),
          <div className="bar"><div style={{ width: `${Math.min(r.percent, 100)}%` }} /><span>{r.percent} %</span></div>])} />}
      </Card>
      <Card title="Odučené hodiny učitelů po měsících">
        <Table head={["Měsíc", "Učitel", "Hodin"]} rows={billing.data.hours.map((h: any) => [h.month, h.teacher, h.hours])} />
      </Card>
    </>
  );
}

const PRICE_NAMES: Record<string, string> = {
  individual_30: "Individuální 30 min", individual_45: "Individuální 45 min", individual_60: "Individuální 60 min",
  theory: "Hudební nauka", songbirds: "Little Songbirds", ensemble: "Soubor", rent: "Pronájem nástroje", deposit: "Záloha za nástroj",
};

function YearPrices({ year }: { year: any }) {
  const act = useAction();
  const { me } = useApp();
  const { data, reload } = useLoad<any>(`billing/prices/${year.id}`);
  if (!data) return <Loading />;
  const codes: string[] = data.codes;
  return (
    <Card title={`Ceník ${year.name} (za pololetí)`}>
      {me?.role === "director" ? (
        <Form submit="Uložit ceny" fields={codes.map((c) => ({ name: c, label: PRICE_NAMES[c] ?? c, type: "number" as const, initial: data.prices[c] ?? "" }))}
          onSubmit={(v) => act(async () => { await api(`billing/prices/${year.id}`, "PUT", v); reload(); })} />
      ) : (
        <Table head={["Položka", "Cena"]} rows={codes.map((c) => [PRICE_NAMES[c] ?? c, data.prices[c] == null ? "—" : money(data.prices[c])])} />
      )}
    </Card>
  );
}

export function Prices() {
  const act = useAction();
  const { me } = useApp();
  const setup = useLoad<any>("school/setup");
  const rates = useLoad<any[]>("billing/rates");
  if (!setup.data || !rates.data) return <Loading />;
  return (
    <>
      {setup.data.years.map((y: any) => <YearPrices key={y.id} year={y} />)}
      <Card title="Sazby učitelů (Kč za hodinu)">
        {setup.data.teachers.map((x: any) => {
          const rate = rates.data!.find((r) => r.teacher_id === x.id);
          return (
            <div key={x.id} className="row">
              <span className="who">{x.name}</span>
              {me?.role === "director" ? (
                <Form inline submit="Uložit" fields={[
                  { name: "individual", label: "individuální", type: "number", initial: rate?.individual ?? "" },
                  { name: "group", label: "skupinové", type: "number", initial: rate?.group ?? "" },
                ]} onSubmit={(v) => act(async () => { await api(`billing/rates/${x.id}`, "PUT", v); rates.reload(); })} />
              ) : (
                <span>{rate ? `${rate.individual} / ${rate.group} Kč` : "—"}</span>
              )}
            </div>
          );
        })}
      </Card>
    </>
  );
}
