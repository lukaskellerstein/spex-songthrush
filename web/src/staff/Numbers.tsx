// How the school is doing.
import { useState } from "react";
import { Table, useData } from "../ui";
import { day } from "./common";
import { billingTerms, type Term } from "./Instruments";
import { czk } from "./Invoices";
import { lastMonth } from "./Pay";

interface Students { courses: { course: string; students: number; waiting: number }[]; instruments: { instrument: string; students: number; waiting: number }[] }
interface Room { room: string; building: string; booked_hours: number; open_hours: number; percent: number }
interface Outcome { course: string; held: number; excused: number; not_excused: number; cancelled: number }
interface Hours { teacher: string; individual_hours: number; group_hours: number; hours: number }
interface Owed { total: number; invoices: { number: string; family: string; owed: number; due_on: string }[] }

export function Numbers() {
  const [terms] = useData<Term[]>("billing/terms");
  const [term, setTerm] = useState("");
  const [week, setWeek] = useState(() => new Date().toISOString().slice(0, 10));
  const [month, setMonth] = useState(lastMonth);
  const [students] = useData<Students>(term ? `school/numbers/students?term_id=${term}` : null);
  const [outcomes] = useData<Outcome[]>(term ? `school/numbers/lessons?term_id=${term}` : null);
  const [rooms] = useData<Room[]>(week ? `school/numbers/rooms?week_of=${week}` : null);
  const [hours] = useData<Hours[]>(month ? `billing/numbers/hours/${month}` : null);
  const [owed] = useData<Owed>("billing/numbers/unpaid");
  return (
    <section>
      <h1>Přehledy</h1>
      <label>
        Pololetí{" "}
        <select value={term} onChange={(e) => setTerm(e.target.value)}>
          <option value="">vyberte…</option>
          {billingTerms(terms).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>
      {students && <>
        <h2>Žáci podle nástroje</h2>
        <Table head={["Nástroj", "Žáků", "Čeká"]} rows={students.instruments.map((r) => [r.instrument, r.students, r.waiting])} />
        <h2>Žáci podle kurzu</h2>
        <Table head={["Kurz", "Žáků", "Čeká"]} rows={students.courses.map((r) => [r.course, r.students, r.waiting])} />
      </>}
      {outcomes && <>
        <h2>Lekce podle kurzu</h2>
        <Table head={["Kurz", "Proběhlé", "Omluvené", "Neomluvené", "Zrušené"]} rows={outcomes.map((r) => [r.course, r.held, r.excused, r.not_excused, r.cancelled])} />
      </>}
      <h2>Obsazenost učeben</h2>
      <label>Týden <input type="date" value={week} onChange={(e) => setWeek(e.target.value)} /></label>
      <Table head={["Učebna", "Budova", "Obsazeno hodin", "Otevřeno hodin", "Zaplnění"]} rows={rooms?.map((r) => [r.room, r.building, r.booked_hours, r.open_hours, `${r.percent} %`])} />
      <h2>Hodiny učitelů</h2>
      <label>Měsíc <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} /></label>
      <Table head={["Učitel", "Individuální", "Skupinové", "Celkem"]} rows={hours?.map((r) => [r.teacher, r.individual_hours, r.group_hours, r.hours])} />
      <h2>Nezaplacené faktury{owed ? `: ${czk(owed.total)}` : ""}</h2>
      <Table head={["Faktura", "Rodina", "Dluží", "Splatnost"]} rows={owed?.invoices.map((i) => [i.number, i.family, czk(i.owed), day(i.due_on)])} />
    </section>
  );
}
