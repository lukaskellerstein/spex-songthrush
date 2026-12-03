import { useState } from "react";
import { api } from "../api";
import { date, t, time, weekdayOf, WEEKDAYS } from "../i18n";
import { Card, Form, Loading, Table, useAction, useLoad } from "../ui";

export const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n, 12);
export const monday = (d: Date) => addDays(d, -((d.getDay() + 6) % 7));
export const days = WEEKDAYS.cs.map((name, i) => [i, name] as [number, string]);

export function useWeek() {
  const [first, setFirst] = useState(() => monday(new Date()));
  const last = addDays(first, 6);
  const picker = (
    <div className="row">
      <button className="secondary" onClick={() => setFirst(addDays(first, -7))}>← předchozí</button>
      <input type="date" value={iso(first)} onChange={(e) => e.target.value && setFirst(monday(new Date(e.target.value + "T12:00:00")))} />
      <button className="secondary" onClick={() => setFirst(addDays(first, 7))}>další →</button>
      <b>{date(iso(first))} – {date(iso(last))}</b>
    </div>
  );
  return { first: iso(first), last: iso(last), picker };
}

const MARKS = ["attended", "excused", "not_excused", "teacher_cancelled"];

/** One student's mark and note in one lesson; used by the teacher and the office. */
export function MarkRow({ p, base, done, locked }: { p: any; base: string; done: () => void; locked: boolean }) {
  const act = useAction();
  const [note, setNote] = useState(p.note);
  const save = (body: object) => act(async () => { await api(`school/${base}/${p.id}/mark`, "POST", body); done(); });
  return (
    <div className="row">
      <span className="who">{p.name}{!p.confirmed && " (nepotvrzeno)"}</span>
      <select value={p.mark ?? ""} disabled={locked || !p.confirmed} onChange={(e) => e.target.value && save({ mark: e.target.value })}>
        <option value="">neoznačeno</option>
        {MARKS.map((m) => <option key={m} value={m}>{t("cs", `mark.${m}`)}</option>)}
      </select>
      <input placeholder="Poznámka pro rodiče (úkol…)" value={note} disabled={!p.confirmed} onChange={(e) => setNote(e.target.value)}
        onBlur={() => note !== p.note && save({ note })} />
    </div>
  );
}

export const lessonTitle = (x: any) =>
  `${weekdayOf(x.date, "cs")} ${date(x.date)} ${time(x.start)} · ${x.course_cs} (${x.duration} min) · ${x.room_name}` +
  (x.kind === "makeup" ? " · náhradní" : x.kind === "trial" ? " · zkušební" : "") +
  (x.state === "cancelled" ? " · ZRUŠENO" : "");

export function TeacherLessons() {
  const week = useWeek();
  const { data, reload } = useLoad<any[]>(`school/teacher/lessons?first=${week.first}&last=${week.last}`);
  return (
    <>
      <Card title="Moje lekce">{week.picker}</Card>
      {!data ? <Loading /> : data.length === 0 ? <p className="muted">V tomto týdnu nemáte lekce.</p> : data.map((x) => (
        <Card key={x.id}>
          <h3 className={x.state}>{lessonTitle(x)}</h3>
          {x.participants.map((p: any) => <MarkRow key={p.id + p.mark} p={p} base="teacher/participants" done={reload} locked={x.month_closed} />)}
        </Card>
      ))}
    </>
  );
}

export function TeacherStudents() {
  const { data } = useLoad<any[]>("school/teacher/students");
  if (!data) return <Loading />;
  return (
    <Card title="Moji studenti">
      <Table head={["Student", "Telefon rodičů", "E-mail rodičů", "Poznámky"]} rows={data.map((s) => [
        s.name, s.parent_phone, s.parent_email,
        <ul>{s.notes.slice(0, 5).map((n: any, i: number) => <li key={i}>{date(n.date)}: {n.note}</li>)}</ul>,
      ])} />
    </Card>
  );
}

/** Weekly hours per building; used by the teacher for themselves and by the office. */
export function Availability({ path }: { path: string }) {
  const act = useAction();
  const places = useLoad<any>("school/rooms");
  const { data, reload } = useLoad<any[]>(path);
  if (!data || !places.data) return <Loading />;
  const building = (id: string) => places.data.buildings.find((b: any) => b.id === id)?.name;
  const strip = (w: any) => ({ building_id: w.building_id, weekday: w.weekday, starts: w.starts, ends: w.ends });
  const put = (rows: any[]) => act(async () => { await api(path, "PUT", rows.map(strip)); reload(); });
  return (
    <>
      <Table head={["Den", "Od", "Do", "Budova", ""]} rows={data.map((w) => [
        WEEKDAYS.cs[w.weekday], time(w.starts), time(w.ends), building(w.building_id),
        <button className="secondary" onClick={() => put(data.filter((x) => x.id !== w.id))}>Odebrat</button>,
      ])} />
      <Form inline reset submit="Přidat" fields={[
        { name: "weekday", label: "Den", type: "select", options: days },
        { name: "starts", label: "Od", type: "time" },
        { name: "ends", label: "Do", type: "time" },
        { name: "building_id", label: "Budova", type: "select", options: places.data.buildings.map((b: any) => [b.id, b.name]) },
      ]} onSubmit={(v) => put([...data, v])} />
    </>
  );
}

export const TeacherAvailability = () => (
  <Card title="Kdy mohu učit"><Availability path="school/teacher/availability" /></Card>
);

export function FreeTimes() {
  const act = useAction();
  const places = useLoad<any>("school/rooms");
  const { data, reload } = useLoad<any[]>("school/teacher/freetimes");
  if (!data || !places.data) return <Loading />;
  return (
    <Card title="Volné termíny pro náhradní lekce">
      <Form inline reset submit="Nabídnout" fields={[
        { name: "date", label: "Datum", type: "date" },
        { name: "start", label: "Čas", type: "time" },
        { name: "duration", label: "Délka", type: "select", options: [[30, "30 min"], [45, "45 min"], [60, "60 min"]] },
        { name: "room_id", label: "Učebna", type: "select", options: places.data.rooms.map((r: any) => [r.id, r.name]) },
      ]} onSubmit={(v) => act(async () => { await api("school/teacher/freetimes", "POST", v); reload(); })} />
      <Table head={["Datum", "Čas", "Délka", "Učebna", ""]} rows={data.map((f) => [
        date(f.date), time(f.start), `${f.duration} min`, f.room_name,
        f.lesson_id ? "rezervováno" :
          <button className="secondary" onClick={() => act(async () => { await api(`school/teacher/freetimes/${f.id}`, "DELETE"); reload(); })}>Zrušit</button>,
      ])} />
    </Card>
  );
}
