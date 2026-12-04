// New applications and the waiting list.
import { useState } from "react";
import { api } from "../api";
import { Act, Form, Table, useData } from "../ui";
import { day, DAYS, options } from "./common";
import { slotBody, useChoices, type Slot } from "./Timetable";

interface Application {
  id: string;
  student_id: string;
  student: string;
  birth_date: string;
  course_id: string;
  course_cs: string;
  course_kind: string;
  minutes: number;
  preferred: string;
  plays: string;
  status: string;
  created_at: string;
  trial: { date: string; start: string } | null;
  offer: { weekday: number; start: string; teacher: string } | null;
}

function Detail({ application: a, reload }: { application: Application; reload: () => void }) {
  const { teachers, rooms, slotFields, years } = useChoices();
  const term = years?.flatMap((y) => y.terms).find((t) => t.end >= new Date().toISOString().slice(0, 10));
  const [groups] = useData<Slot[]>(a.course_kind === "group" && term ? `school/slots?term_id=${term.id}` : null);
  const path = `school/applications/${a.id}`;
  return (
    <div>
      <h2>{a.student} ({day(a.birth_date)}), {a.course_cs}, {a.minutes} min</h2>
      <p>Hodí se: {a.preferred || "—"}<br />Už hraje: {a.plays || "—"}</p>
      <h3>Pozvat na zkušební lekci zdarma</h3>
      <Form
        fields={[
          { name: "teacher_id", label: "Učitel", type: "select", options: options(teachers, (t) => t.name) },
          { name: "room_id", label: "Učebna", type: "select", options: rooms },
          { name: "date", label: "Datum", type: "date" },
          { name: "start", label: "Začátek", type: "time" },
          { name: "minutes", label: "Délka", type: "number", value: 30 },
        ]}
        submit="Pozvat" done={reload} onSubmit={(v) => api("POST", `${path}/trial`, v)}
      />
      <h3>Nabídnout místo</h3>
      {a.course_kind === "group" ? (
        <Form
          fields={[
            { name: "slot_id", label: "Skupina", type: "select",
              options: options(groups?.filter((g) => g.course_cs === a.course_cs), (g) => `${DAYS[g.weekday]} ${g.start} (${g.places.length})`) },
            { name: "start_date", label: "Od data", type: "date", optional: true },
          ]}
          submit="Nabídnout" done={reload}
          onSubmit={(v) => api("POST", `${path}/offer`, { ...v, student_id: a.student_id })}
        />
      ) : (
        <Form
          fields={[{ name: "start_date", label: "Od data", type: "date", optional: true },
            ...slotFields.map((f) => f.name === "course_id" ? { ...f, value: a.course_id } : f.name === "minutes" ? { ...f, value: a.minutes } : f)]}
          submit="Nabídnout" done={reload}
          onSubmit={(v) => api("POST", `${path}/offer`, { student_id: a.student_id, start_date: v.start_date, slot: slotBody(v) })}
        />
      )}
      <Act label="Stáhnout přihlášku" done={reload} run={() => api("POST", `${path}/withdraw`)} />
    </div>
  );
}

export function Applications() {
  const [items, reload] = useData<Application[]>("school/applications");
  const [freed, reloadFreed] = useData<{ id: string; course_cs: string; first: Application }[]>("school/freed");
  const [id, setId] = useState("");
  const chosen = items?.find((a) => a.id === id);
  const sorted = [...(items ?? [])].sort((a, b) => a.course_cs.localeCompare(b.course_cs, "cs") || a.created_at.localeCompare(b.created_at));
  return (
    <section>
      <h1>Přihlášky a pořadník</h1>
      {!!freed?.length && (
        <>
          <h2>Uvolnilo se místo</h2>
          <Table head={["Kurz", "První v pořadníku", ""]}
            rows={freed.map((f) => [f.course_cs, f.first.student,
              <Act key="x" label="Vyřízeno" done={reloadFreed} run={() => api("POST", `school/freed/${f.id}/done`)} />])} />
        </>
      )}
      <Table
        head={["Kurz", "Přišla", "Žák", "Stav", "Zkušební", ""]}
        rows={items && sorted.map((a) => [a.course_cs, day(a.created_at.slice(0, 10)), a.student,
          a.status === "offered" && a.offer ? `nabídnuto: ${DAYS[a.offer.weekday]} ${a.offer.start}, ${a.offer.teacher}` : "čeká",
          a.trial ? `${day(a.trial.date)} ${a.trial.start}` : "",
          <button key="x" onClick={() => setId(a.id)}>Otevřít</button>])}
      />
      {chosen && <Detail key={chosen.id} application={chosen} reload={() => { reload(); reloadFreed(); }} />}
    </section>
  );
}
