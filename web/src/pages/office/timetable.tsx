import { useState } from "react";
import { api } from "../../api";
import { date, time, WEEKDAYS } from "../../i18n";
import { Card, Form, Loading, Table, Toggle, useAction, useLoad } from "../../ui";
import { days, lessonTitle, MarkRow, useWeek } from "../teacher";
import { byId, roomOptions, teacherOptions, termOptions } from "./people";

/** Who goes on into a term. A late family's time is held, but not offered, until the date. */
function GoingOn({ setup }: { setup: any }) {
  const next = setup.years.flatMap((y: any) => y.terms)
    .filter((t: any) => t.starts > setup.today)
    .sort((a: any, b: any) => a.starts.localeCompare(b.starts))[0];
  const [term, setTerm] = useState<string>(next?.id ?? setup.current_term_id ?? "");
  const { data } = useLoad<any[]>(term ? `school/reenrolment?term_id=${term}` : null);
  const state = (e: any) => {
    if (e.status === "awaiting") return e.unpaid ? <b>⚠ nenabídnuto – neplatí (držíme do {date(e.confirm_by)})</b> : `čeká na potvrzení do ${date(e.confirm_by)}`;
    const text = ({ active: "pokračuje", lapsed: "nepokračuje", declined: "ukončeno", ended: "ukončeno" } as Record<string, string>)[e.status];
    return text + (e.unpaid ? " ⚠ neplatí" : "");
  };
  return (
    <Card title="Kdo pokračuje">
      <select value={term} onChange={(e) => setTerm(e.target.value)}>
        {termOptions(setup).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
      <p className="muted">Po zaplacení se nabídka odešle sama. Platby převodem se projeví až po načtení výpisu, načtěte ho proto před termínem potvrzení.</p>
      <Table head={["Student", "Kurz", "Učitel", "Kdy", "Stav"]} rows={(data ?? []).map((e) => [
        e.student_name, e.course_cs, e.teacher_name, `${WEEKDAYS.cs[e.weekday]} ${time(e.start)}`, state(e),
      ])} />
    </Card>
  );
}

/** The weekly timetable of a term, group slots, re-enrolment. */
export function Timetable() {
  const act = useAction();
  const setup = useLoad<any>("school/setup");
  const [chosen, setTerm] = useState("");
  const term = chosen || setup.data?.current_term_id || "";
  const slots = useLoad<any[]>(term ? `school/slots?term_id=${term}` : null);
  const [asked, setAsked] = useState(0);
  if (!setup.data) return <Loading />;
  const s = setup.data;
  return (
    <>
      <Card title="Týdenní rozvrh">
        <select value={term} onChange={(e) => setTerm(e.target.value)}>
          {termOptions(s).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        {days.map(([day, name]) => {
          const rows = (slots.data ?? []).filter((x) => x.weekday === day);
          if (!rows.length) return null;
          return (
            <div key={day}>
              <h3>{name}</h3>
              <Table head={["Čas", "Učebna", "Učitel", "Kurz", "Studenti"]} rows={rows.map((x) => [
                `${time(x.start)} (${x.duration})`, x.room_name, x.teacher_name,
                x.course_cs + (x.course_kind === "group" ? ` ${x.students.length}/${x.capacity}` : ""),
                x.students.map((st: any) => st.name + (st.status !== "active" ? ` (${st.status === "offered" ? "nabídnuto" : "nepotvrzeno"})` : "")).join(", "),
              ])} />
            </div>
          );
        })}
        <p className="muted">Individuální hodina vzniká nabídkou místa u přihlášky.</p>
      </Card>
      <Card title="Nová skupina">
        <Form key={term} reset submit="Přidat do rozvrhu" fields={[
          { name: "course_id", label: "Kurz", type: "select", options: s.courses.filter((c: any) => c.kind === "group").map((c: any) => [c.id, c.name_cs]) },
          { name: "teacher_id", label: "Učitel", type: "select", options: teacherOptions(s) },
          { name: "room_id", label: "Učebna", type: "select", options: roomOptions(s) },
          { name: "weekday", label: "Den", type: "select", options: days },
          { name: "start", label: "Čas", type: "time" },
        ]} onSubmit={(v) => act(async () => { await api("school/slots", "POST", { ...v, term_id: term }); slots.reload(); })} />
      </Card>
      <Card title="Potvrzení na další pololetí">
        <p>Současní studenti dostanou stejný čas a učitele. Kdo do termínu nepotvrdí, o místo přijde.</p>
        <Form submit="Vyzvat k potvrzení" fields={[
          { name: "from_term_id", label: "Z pololetí", type: "select", options: termOptions(s), initial: s.current_term_id },
          { name: "to_term_id", label: "Na pololetí", type: "select", options: termOptions(s) },
          { name: "confirm_by", label: "Potvrdit do (před začátkem pololetí)", type: "date" },
        ]} onSubmit={(v) => act(async () => {
          const r = await api("school/reenrolment", "POST", v);
          alert(`Vyzváno: ${r.asked}.` + (r.held ? ` Nenabídnuto kvůli neplacení: ${r.held}.` : "") + (r.failed.length ? ` Nešlo přenést: ${r.failed.map((f: any) => f.student).join(", ")}` : ""));
          slots.reload();
          setAsked((n) => n + 1);
        })} />
      </Card>
      <GoingOn key={asked} setup={s} />
    </>
  );
}

/** Single lessons: mark, cancel, move; teacher ill; group lessons waiting for a new date. */
export function Lessons() {
  const act = useAction();
  const week = useWeek();
  const setup = useLoad<any>("school/setup");
  const [teacher, setTeacher] = useState("");
  const lessons = useLoad<any[]>(`school/lessons?first=${week.first}&last=${week.last}${teacher ? `&teacher_id=${teacher}` : ""}`);
  const toMove = useLoad<any[]>("school/lessons/to-move");
  const [open, setOpen] = useState<string | null>(null);
  if (!setup.data) return <Loading />;
  const s = setup.data;
  const reload = () => { lessons.reload(); toMove.reload(); };
  const cancel = (id: string, by: string) => confirm("Zrušit lekci? Rodiče dostanou zprávu.") &&
    act(async () => { await api(`school/lessons/${id}/cancel`, "POST", { by }); reload(); });
  const moveForm = (x: any) => (
    <Form inline submit="Přesunout" fields={[
      { name: "date", label: "Datum", type: "date" },
      { name: "start", label: "Čas", type: "time", initial: time(x.start) },
      { name: "room_id", label: "Učebna", type: "select", options: roomOptions(s), initial: x.room_id },
    ]} onSubmit={(v) => act(async () => { await api(`school/lessons/${x.id}/move`, "POST", v); reload(); })} />
  );
  return (
    <>
      <Card title="Učitel je nemocný">
        <Form inline submit="Zrušit všechny jeho lekce" fields={[
          { name: "teacher_id", label: "Učitel", type: "select", options: teacherOptions(s) },
          { name: "first", label: "Od", type: "date", initial: s.today },
          { name: "last", label: "Do", type: "date", initial: s.today },
        ]} onSubmit={async ({ teacher_id, ...v }) => {
          if (!confirm("Zrušit všechny lekce učitele v těchto dnech? Rodiče dostanou zprávu.")) return false;
          return act(async () => { const r = await api(`school/teachers/${teacher_id}/cancel-days`, "POST", v); alert(`Zrušeno lekcí: ${r.cancelled}`); reload(); });
        }} />
      </Card>
      {!!toMove.data?.length && (
        <Card title="Skupinové lekce k přesunutí">
          {toMove.data.map((x) => <div key={x.id}><p>{lessonTitle(x)} · {x.teacher_name}</p>{moveForm(x)}</div>)}
        </Card>
      )}
      <Card title="Lekce">
        {week.picker}
        <select value={teacher} onChange={(e) => setTeacher(e.target.value)}>
          <option value="">všichni učitelé</option>
          {teacherOptions(s).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        {!lessons.data ? <Loading /> : lessons.data.map((x) => (
          <div key={x.id} className="lesson">
            <div className="row">
              <span className={x.state}>{lessonTitle(x)} · {x.teacher_name} · {x.participants.map((p: any) => p.name).join(", ")}</span>
              <button className="secondary" onClick={() => setOpen(open === x.id ? null : x.id)}>Upravit</button>
            </div>
            {open === x.id && (
              <div className="panel">
                {x.participants.map((p: any) => <MarkRow key={p.id + p.mark} p={p} base="participants" done={reload} locked={x.month_closed} />)}
                {x.state === "scheduled" && (
                  <div className="row">
                    <button className="secondary" onClick={() => cancel(x.id, "teacher")}>Zrušil učitel</button>
                    <button className="secondary" onClick={() => cancel(x.id, "school")}>Zrušila škola</button>
                  </div>
                )}
                {x.course_kind === "group" && x.kind === "regular" && moveForm(x)}
              </div>
            )}
          </div>
        ))}
      </Card>
    </>
  );
}

export function Concerts() {
  const act = useAction();
  const setup = useLoad<any>("school/setup");
  const concerts = useLoad<any[]>("school/concerts");
  const students = useLoad<any[]>("billing/students");
  if (!setup.data || !concerts.data) return <Loading />;
  const s = setup.data;
  return (
    <>
      <Card title="Nový koncert">
        <p>Koncert zabere sál a učitele z programu. Lekce, které se s ním kryjí, zruší škola.</p>
        <Form reset submit="Naplánovat" fields={[
          { name: "title", label: "Název" },
          { name: "date", label: "Datum", type: "date" },
          { name: "start", label: "Od", type: "time" },
          { name: "end", label: "Do", type: "time" },
          { name: "room_id", label: "Sál", type: "select", options: s.rooms.filter((r: any) => r.is_hall).map((r: any) => [r.id, r.name]) },
        ]} onSubmit={(v) => act(async () => { await api("school/concerts", "POST", v); concerts.reload(); })} />
      </Card>
      {concerts.data.map((c) => (
        <Card key={c.id} title={`${c.title} — ${date(c.date)} ${time(c.start)}–${time(c.end)}, ${c.room_name}`}>
          <Table head={["Student", "Skladba", "Učitel", "Focení"]} rows={c.program.map((p: any) => [p.student_name, p.piece, p.teacher_name, p.photo_consent ? "ano" : "NE"])} />
          <Form inline reset submit="Přidat do programu" fields={[
            { name: "student_id", label: "Student", type: "select", options: students.data?.map((x) => [x.id, `${x.name} (${x.family_name})`]) },
            { name: "teacher_id", label: "Učitel", type: "select", options: teacherOptions(s) },
            { name: "piece", label: "Skladba" },
          ]} onSubmit={(v) => act(async () => { const r = await api(`school/concerts/${c.id}/items`, "POST", v); concerts.reload(); if (r.cancelled) alert(`Zrušeno kolidujících lekcí: ${r.cancelled}`); })} />
          <button className="secondary" onClick={() => confirm("Smazat koncert? Zrušené lekce zůstanou zrušené.") && act(async () => { await api(`school/concerts/${c.id}`, "DELETE"); concerts.reload(); })}>Smazat koncert</button>
        </Card>
      ))}
    </>
  );
}

export function Setup() {
  const act = useAction();
  const { data: s, reload } = useLoad<any>("school/setup");
  if (!s) return <Loading />;
  const post = (path: string, body: object, method = "POST") => act(async () => { await api(path, method, body); reload(); });
  return (
    <>
      {s.years.map((y: any) => (
        <Card key={y.id} title={`Školní rok ${y.name}`}>
          <p>{y.terms.map((term: any) => `${term.number}. pololetí ${date(term.starts)} – ${date(term.ends)}`).join(" · ")}</p>
          <p className="muted">Prázdniny zadejte před sestavením rozvrhu. Státní svátky jsou doplněny automaticky.</p>
          <Table head={["Od", "Do", "Název", ""]} rows={y.days_off.map((d: any) => [date(d.starts), date(d.ends), d.name,
            d.holiday ? "svátek" : <button className="secondary" onClick={() => post(`school/daysoff/${d.id}`, {}, "DELETE")}>Odebrat</button>])} />
          <Form inline reset submit="Přidat prázdniny" fields={[
            { name: "name", label: "Název" }, { name: "starts", label: "Od", type: "date" }, { name: "ends", label: "Do", type: "date" },
          ]} onSubmit={(v) => post(`school/years/${y.id}/daysoff`, v)} />
        </Card>
      ))}
      <Card title="Nový školní rok">
        <Form reset submit="Založit" fields={[
          { name: "name", label: "Název (např. 2027/28)" },
          { name: "first_starts", label: "1. pololetí od", type: "date" }, { name: "first_ends", label: "do", type: "date" },
          { name: "second_starts", label: "2. pololetí od", type: "date" }, { name: "second_ends", label: "do", type: "date" },
        ]} onSubmit={(v) => post("school/years", v)} />
      </Card>
      <Card title="Budovy a otevírací doba">
        {s.buildings.map((b: any) => (
          <p key={b.id}><b>{b.name}</b>: {s.hours.filter((h: any) => h.building_id === b.id).map((h: any) => `${WEEKDAYS.cs[h.weekday]} ${time(h.opens)}–${time(h.closes)}`).join(", ")}</p>
        ))}
        <Form inline submit="Uložit dobu (prázdné = zavřeno)" fields={[
          { name: "building_id", label: "Budova", type: "select", options: s.buildings.map((b: any) => [b.id, b.name]) },
          { name: "weekday", label: "Den", type: "select", options: days },
          { name: "opens", label: "Od", type: "time", optional: true }, { name: "closes", label: "Do", type: "time", optional: true },
        ]} onSubmit={({ building_id, ...v }) => post(`school/buildings/${building_id}/hours`, v, "PUT")} />
        <Form inline reset submit="Přidat budovu" fields={[{ name: "name", label: "Nová budova" }]} onSubmit={(v) => post("school/buildings", v)} />
      </Card>
      <Card title="Učebny">
        <Table head={["Budova", "Učebna", "Míst", "Vybavení"]} rows={s.rooms.map((r: any) => [byId(s.buildings, r.building_id)?.name, r.name, r.capacity,
          [r.grand_piano ? "křídlo" : r.has_piano && "klavír", r.drum_room && "bicí", r.is_hall && "sál"].filter(Boolean).join(", ")])} />
        <Toggle label="Nová učebna">{() => (
          <Form reset submit="Přidat" fields={[
            { name: "building_id", label: "Budova", type: "select", options: s.buildings.map((b: any) => [b.id, b.name]) },
            { name: "name", label: "Název" }, { name: "capacity", label: "Míst", type: "number" },
            { name: "has_piano", label: "klavír", type: "checkbox" }, { name: "grand_piano", label: "křídlo", type: "checkbox" },
            { name: "drum_room", label: "bicí", type: "checkbox" }, { name: "is_hall", label: "sál", type: "checkbox" },
          ]} onSubmit={(v) => post("school/rooms", v)} />
        )}</Toggle>
      </Card>
      <Card title="Kurzy">
        <Table head={["Kurz", "Anglicky", "Druh", "Délka", "Míst", "Věk"]} rows={s.courses.map((c: any) => [c.name_cs, c.name_en, c.kind === "group" ? "skupinový" : "individuální", c.duration ?? "", c.kind === "group" ? c.capacity : "", c.age_min || c.age_max ? `${c.age_min ?? ""}–${c.age_max ?? ""}` : ""])} />
        <Toggle label="Nový skupinový kurz">{() => (
          <Form reset submit="Přidat" fields={[
            { name: "name_cs", label: "Název česky" }, { name: "name_en", label: "Název anglicky" },
            { name: "duration", label: "Délka (min)", type: "number" }, { name: "capacity", label: "Míst", type: "number" },
            { name: "age_min", label: "Věk od", type: "number", optional: true }, { name: "age_max", label: "Věk do", type: "number", optional: true },
            { name: "price_code", label: "Ceník", type: "select", options: [["theory", "hudební nauka"], ["songbirds", "Little Songbirds"], ["ensemble", "soubor"]] },
          ]} onSubmit={(v) => post("school/courses", { ...v, kind: "group" })} />
        )}</Toggle>
      </Card>
    </>
  );
}
