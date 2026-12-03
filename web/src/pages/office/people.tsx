import { useState } from "react";
import { api } from "../../api";
import { date, t, time, WEEKDAYS } from "../../i18n";
import { Card, Field, Form, Loading, Table, Toggle, useAction, useApp, useLoad } from "../../ui";
import { Availability, days } from "../teacher";

export const byId = (rows: any[], id: string) => rows.find((r) => r.id === id);
export const teacherOptions = (setup: any): [string, string][] => setup.teachers.filter((x: any) => x.active).map((x: any) => [x.id, x.name]);
export const roomOptions = (setup: any): [string, string][] =>
  setup.rooms.map((r: any) => [r.id, `${byId(setup.buildings, r.building_id)?.name}: ${r.name}`]);
export const termOptions = (setup: any): [string, string][] =>
  setup.years.flatMap((y: any) => y.terms.map((term: any) => [term.id, `${y.name} / ${term.number}. pololetí`]));

function OfferForm({ a, setup, done }: { a: any; setup: any; done: () => void }) {
  const act = useAction();
  const [term, setTerm] = useState<string>(setup.current_term_id ?? "");
  const slots = useLoad<any[]>(a.course_kind === "group" && term ? `school/slots?term_id=${term}` : null);
  const send = (path: string, v: object) => act(async () => { await api(`school/applications/${a.id}/${path}`, "POST", v); done(); });
  if (a.course_kind === "group") {
    return (
      <>
        <label><span>Pololetí</span>
          <select value={term} onChange={(e) => setTerm(e.target.value)}>
            {termOptions(setup).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
        <Form submit="Nabídnout místo" fields={[
          { name: "slot_id", label: "Skupina", type: "select", options: (slots.data ?? []).filter((s) => s.course_id === a.course_id).map((s) => [s.id, `${WEEKDAYS.cs[s.weekday]} ${time(s.start)} ${s.teacher_name} (${s.students.length}/${s.capacity})`]) },
          { name: "starts", label: "Začátek (jen pokud později)", type: "date", optional: true },
        ]} onSubmit={(v) => send("offer-group", v)} />
      </>
    );
  }
  return (
    <Form submit="Nabídnout místo" fields={[
      { name: "term_id", label: "Pololetí", type: "select", options: termOptions(setup), initial: setup.current_term_id },
      { name: "teacher_id", label: "Učitel", type: "select", options: teacherOptions(setup) },
      { name: "room_id", label: "Učebna", type: "select", options: roomOptions(setup) },
      { name: "weekday", label: "Den", type: "select", options: days },
      { name: "start", label: "Čas", type: "time" },
      { name: "starts", label: "Začátek (jen pokud později)", type: "date", optional: true },
    ]} onSubmit={(v) => send("offer-individual", v)} />
  );
}

export function Applications() {
  const act = useAction();
  const setup = useLoad<any>("school/setup");
  const { data, reload } = useLoad<any[]>("school/applications");
  const [filter, setFilter] = useState("");
  if (!data || !setup.data) return <Loading />;
  const rows = data.filter((a) => !filter || a.status === filter);
  const post = (path: string) => act(async () => { await api(path, "POST"); reload(); });
  const labels: Record<string, string> = { new: "nová", trial: "zkušební lekce", offered: "nabídnuto", waiting: "čekací listina", declined: "odmítnuto" };
  return (
    <>
      <Card title="Přihlášky a čekací listina">
        <select value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">vše</option>
          {Object.entries(labels).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <p className="muted">Na čekací listině platí pořadí podle data přihlášky; „1.“ je na řadě jako první.</p>
      </Card>
      {rows.length === 0 && <p className="muted">Žádné přihlášky.</p>}
      {rows.map((a) => (
        <Card key={a.id} title={`${a.student_name} — ${a.course_cs}${a.duration ? ` ${a.duration} min` : ""}`}>
          <p>
            <b>{labels[a.status]}</b>{a.position && ` · ${a.position}. v pořadí`} · přihláška {date(a.created_at)} · narození {date(a.birth_date)}<br />
            {a.family.name}, {a.family.email}, {a.family.phone}<br />
            Vyhovuje: {a.preferred || "—"} · Už hraje: {a.experience || "—"}
            {a.trial && <><br />Zkušební lekce: {date(a.trial.date)} {time(a.trial.start)}, {a.trial.teacher_name}, {a.trial.room_name}</>}
          </p>
          {a.status !== "offered" && (
            <div className="row">
              <Toggle label="Zkušební lekce">{(close) => (
                <Form submit="Naplánovat" fields={[
                  { name: "date", label: "Datum", type: "date" },
                  { name: "start", label: "Čas", type: "time" },
                  { name: "teacher_id", label: "Učitel", type: "select", options: teacherOptions(setup.data) },
                  { name: "room_id", label: "Učebna", type: "select", options: roomOptions(setup.data) },
                ]} onSubmit={(v) => act(async () => { await api(`school/applications/${a.id}/trial`, "POST", v); close(); reload(); })} />
              )}</Toggle>
              <Toggle label="Nabídnout místo">{() => <OfferForm a={a} setup={setup.data} done={reload} />}</Toggle>
              {a.status !== "waiting" && <button className="secondary" onClick={() => post(`school/applications/${a.id}/wait`)}>Na čekací listinu</button>}
              <button className="secondary" onClick={() => confirm("Zrušit přihlášku?") && post(`school/applications/${a.id}/withdraw`)}>Zrušit přihlášku</button>
            </div>
          )}
        </Card>
      ))}
    </>
  );
}

const familyFields = (f?: any): Field[] => [
  { name: "name", label: "Jméno rodiny / dospělého studenta", initial: f?.name },
  { name: "email", label: "E-mail", type: "email", initial: f?.email },
  { name: "phone", label: "Telefon", initial: f?.phone, optional: true },
  { name: "language", label: "Jazyk", type: "select", options: [["cs", "čeština"], ["en", "angličtina"]], initial: f?.language ?? "cs" },
];

/** Another time, teacher or group for a running place: nothing is invoiced again. */
function ChangePlace({ e, setup, done }: { e: any; setup: any; done: () => void }) {
  const act = useAction();
  const group = setup.courses.find((c: any) => c.name_cs === e.course_cs)?.kind === "group";
  const slots = useLoad<any[]>(group ? `school/slots?term_id=${e.term_id}` : null);
  const fields: Field[] = group
    ? [{ name: "slot_id", label: "Jiná skupina", type: "select", options: (slots.data ?? []).filter((s) => s.course_cs === e.course_cs && s.id !== e.slot_id).map((s) => [s.id, `${WEEKDAYS.cs[s.weekday]} ${time(s.start)} ${s.teacher_name}`]) }]
    : [
        { name: "teacher_id", label: "Učitel", type: "select", options: teacherOptions(setup) },
        { name: "room_id", label: "Učebna", type: "select", options: roomOptions(setup) },
        { name: "weekday", label: "Den", type: "select", options: days },
        { name: "start", label: "Čas", type: "time", initial: time(e.start) },
      ];
  return (
    <Form submit="Změnit" fields={[...fields, { name: "from_date", label: "Od data", type: "date", initial: setup.today }]}
      onSubmit={(v) => act(async () => { await api(`school/enrolments/${e.id}/change`, "POST", v); done(); })} />
  );
}

function Family({ id, done }: { id: string; done: () => void }) {
  const act = useAction();
  const setup = useLoad<any>("school/setup");
  const { data, reload } = useLoad<any>(`school/families/${id}`);
  if (!data || !setup.data) return <Loading />;
  const status: Record<string, string> = { offered: "nabídnuto", awaiting: "čeká na potvrzení", active: "chodí", declined: "odmítnuto", lapsed: "nepotvrzeno", ended: "ukončeno" };
  return (
    <Card title={data.name}>
      <Form fields={familyFields(data)} submit="Uložit" onSubmit={(v) => act(async () => { await api(`school/families/${id}`, "PUT", v); reload(); done(); })} />
      <h3>Studenti</h3>
      <ul>{data.students.map((s: any) => <li key={s.id}>{s.name}, {date(s.birth_date)}, focení: {s.photo_consent ? "ano" : "ne"}</li>)}</ul>
      <h3>Kurzy</h3>
      <Table head={["Student", "Kurz", "Pololetí", "Kdy", "Stav", ""]} rows={data.enrolments.map((e: any) => [
        e.student_name, e.course_cs, e.term_number, `${WEEKDAYS.cs[e.weekday]} ${time(e.start)} ${e.teacher_name}`, status[e.status],
        ["active", "awaiting", "offered"].includes(e.status) && (
          <div className="row">
            <Toggle label="Změnit čas / učitele">{() => <ChangePlace e={e} setup={setup.data} done={reload} />}</Toggle>
            <Toggle label="Ukončit">{() => (
              <>
                <p>Jen když student končí. Pro jiný čas nebo učitele použijte „Změnit“, jinak se bude fakturovat znovu.</p>
                <Form inline submit="Ukončit" fields={[{ name: "last_day", label: "Poslední den", type: "date", initial: setup.data.today }]}
                  onSubmit={(v) => act(async () => { await api(`school/enrolments/${e.id}/end`, "POST", v); reload(); })} />
              </>
            )}</Toggle>
          </div>
        ),
      ])} />
      <div className="row">
        <Toggle label="Nová přihláška">{() => (
          <Form reset submit="Přidat přihlášku" fields={[
            { name: "child_name", label: "Student" },
            { name: "birth_date", label: "Datum narození", type: "date" },
            { name: "course_id", label: "Kurz", type: "select", options: setup.data.courses.map((c: any) => [c.id, c.name_cs]) },
            { name: "duration", label: "Délka (individuální)", type: "select", options: [[30, "30"], [45, "45"], [60, "60"]], optional: true },
          ]} onSubmit={(v) => act(() => api("school/applications", "POST", { ...v, duration: v.duration || null, family_id: id }))} />
        )}</Toggle>
        <Toggle label="Rodina odchází">{() => (
          <>
            <p>Ukončí všechny kurzy. Rok po tomto dni se údaje smažou (faktury zůstanou 10 let).</p>
            <Form inline submit="Potvrdit odchod" fields={[{ name: "left_on", label: "Poslední den", type: "date", initial: setup.data.today }]}
              onSubmit={(v) => act(async () => { await api(`school/families/${id}/left`, "POST", v); reload(); })} />
          </>
        )}</Toggle>
      </div>
      {data.left_on && <p className="warning">Odešli {date(data.left_on)}.</p>}
    </Card>
  );
}

export function Families() {
  const act = useAction();
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const { data, reload } = useLoad<any[]>(`school/families?q=${encodeURIComponent(q)}`);
  return (
    <>
      {selected && <Family key={selected} id={selected} done={reload} />}
      <Card title="Rodiny">
        <input placeholder="Hledat jméno nebo e-mail" value={q} onChange={(e) => setQ(e.target.value)} />
        <Toggle label="Nová rodina">{(close) => (
          <Form fields={familyFields()} submit="Založit" onSubmit={(v) => act(async () => { const f = await api("school/families", "POST", v); setSelected(f.id); close(); reload(); })} />
        )}</Toggle>
        {data && <Table head={["Rodina", "Studenti", "E-mail", "Telefon", ""]} rows={data.map((f) => [
          f.name + (f.blocked ? " ⚠ neplatí" : ""), f.students.join(", "), f.email, f.phone,
          <button className="secondary" onClick={() => { setSelected(f.id); window.scrollTo(0, 0); }}>Otevřít</button>,
        ])} />}
      </Card>
    </>
  );
}

export function Accounts() {
  const act = useAction();
  const { me } = useApp();
  const { data, reload } = useLoad<any[]>("identity/accounts");
  const [teacher, setTeacher] = useState<string | null>(null);
  const makes = me?.role === "director" ? "office" : "teacher";
  const change = (id: string, body: object) => act(async () => { await api(`identity/accounts/${id}`, "PATCH", body); reload(); });
  const roles: Record<string, string> = { director: "ředitel", office: "kancelář", teacher: "učitel" };
  return (
    <>
      <Card title={makes === "office" ? "Nový účet kanceláře" : "Nový účet učitele"}>
        <Form reset submit="Založit účet" fields={[
          { name: "name", label: "Jméno" },
          { name: "email", label: "E-mail", type: "email" },
          { name: "password", label: "Počáteční heslo (aspoň 10 znaků)", type: "password" },
        ]} onSubmit={(v) => act(async () => { await api("identity/accounts", "POST", { ...v, role: makes }); reload(); })} />
      </Card>
      {teacher && (
        <Card title={`Kdy může učit: ${data?.find((a) => a.id === teacher)?.name}`}>
          <Availability key={teacher} path={`school/teachers/${teacher}/availability`} />
        </Card>
      )}
      <Card title="Účty">
        {!data ? <Loading /> : <Table head={["Jméno", "E-mail", "Role", "Stav", ""]} rows={data.map((a) => [
          a.name, a.email, roles[a.role], a.active ? "aktivní" : "vypnutý",
          a.role === "director" ? "" : (
            <div className="row">
              {a.role === "teacher" && <button className="secondary" onClick={() => setTeacher(a.id)}>Rozvrh hodin</button>}
              <button className="secondary" onClick={() => change(a.id, { active: !a.active })}>{a.active ? "Vypnout" : "Zapnout"}</button>
              <Toggle label="Nové heslo">{(close) => (
                <Form inline submit="Nastavit" fields={[{ name: "password", label: "Heslo", type: "password" }]}
                  onSubmit={async (v) => { await change(a.id, v); close(); }} />
              )}</Toggle>
            </div>
          ),
        ])} />}
      </Card>
    </>
  );
}

export function MyPassword() {
  const act = useAction();
  return (
    <Card title="Změna hesla">
      <Form reset submit={t("cs", "save")} fields={[
        { name: "old", label: "Současné heslo", type: "password" },
        { name: "new", label: "Nové heslo (aspoň 10 znaků)", type: "password" },
      ]} onSubmit={(v) => act(() => api("identity/password", "POST", v))} />
    </Card>
  );
}
