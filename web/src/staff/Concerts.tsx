// Student concerts: the program, photo consent and what gives way.
import { useState } from "react";
import { api } from "../api";
import { Act, Form, Table, useData } from "../ui";
import { day, options, type Building, type Teacher } from "./common";
import type { Family } from "./Families";

interface Item { student_id: string; student?: string; photo_consent?: boolean | null; teacher_id: string; teacher?: string; piece: string }
interface Concert { id: string; title: string; date: string; start: string; end: string; minutes: number; room_id: string; room: string; status: string; program: Item[] }

const consent = (v: boolean | null | undefined) => (v === true ? "ano" : v === false ? "NE" : "neodpovězeno");
const body = (c: Concert, program: Item[]) => ({
  title: c.title, date: c.date, start: c.start, minutes: c.minutes, room_id: c.room_id,
  program: program.map((p) => ({ student_id: p.student_id, teacher_id: p.teacher_id, piece: p.piece })),
});

export function Concerts() {
  const [concerts, reload] = useData<Concert[]>("school/concerts");
  const [buildings] = useData<Building[]>("school/setup/buildings");
  const [teachers] = useData<Teacher[]>("school/teachers");
  const [families] = useData<Family[]>("school/families");
  const [chosen, setChosen] = useState("");
  const concert = concerts?.find((c) => c.id === chosen);
  const rooms = (buildings ?? []).flatMap((b) => b.rooms.map((r) => [r.id, `${r.name} (${b.name})`] as [string, string]));
  const students = (families ?? []).flatMap((f) => f.students.map((s) => ({ id: s.id, name: `${s.last_name} ${s.first_name}` })));
  return (
    <section>
      <h1>Koncerty</h1>
      <Table
        head={["Datum", "Čas", "Název", "Sál", "Stav", ""]}
        rows={concerts?.map((c) => [day(c.date), `${c.start}–${c.end}`, c.title, c.room,
          c.status === "confirmed" ? "potvrzený" : "návrh",
          <span key="x">
            <button type="button" onClick={() => setChosen(c.id)}>Program</button>
            {c.status !== "confirmed" && <Act label="Potvrdit" done={reload} run={async () => {
              const lessons = await api<{ date: string }[]>("GET", `school/concerts/${c.id}/clashes`);
              if (window.confirm(`Potvrdit koncert? Škola zruší ${lessons.length} lekcí, které se s ním kryjí.`)) await api("POST", `school/concerts/${c.id}/confirm`);
            }} />}
            <Act label="Odvolat" done={reload} run={async () => {
              if (window.confirm("Opravdu odvolat koncert? Zrušené lekce zůstanou zrušené.")) await api("DELETE", `school/concerts/${c.id}`);
            }} />
          </span>])}
      />
      {concert && <>
        <h2>Program: {concert.title}</h2>
        <Table
          head={["Žák", "Skladba", "Učitel", "Focení", ""]}
          rows={concert.program.map((p, i) => [p.student, p.piece, p.teacher, consent(p.photo_consent),
            <Act key="x" label="Odebrat" done={reload} run={() => api("PUT", `school/concerts/${concert.id}`, body(concert, concert.program.filter((_, n) => n !== i)))} />])}
        />
        <Form
          fields={[
            { name: "student_id", label: "Žák", type: "select", options: options(students, (s) => s.name) },
            { name: "piece", label: "Skladba" },
            { name: "teacher_id", label: "Učitel", type: "select", options: options(teachers, (t) => t.name) },
          ]}
          submit="Přidat do programu" done={reload}
          onSubmit={(v) => api("PUT", `school/concerts/${concert.id}`, body(concert, [...concert.program, v as unknown as Item]))}
        />
      </>}
      <h2>Nový koncert</h2>
      <Form
        fields={[
          { name: "title", label: "Název" },
          { name: "date", label: "Datum", type: "date" },
          { name: "start", label: "Začátek", type: "time" },
          { name: "minutes", label: "Délka v minutách", type: "number", value: 120 },
          { name: "room_id", label: "Sál", type: "select", options: rooms },
        ]}
        submit="Naplánovat" done={reload} onSubmit={(v) => api("POST", "school/concerts", v)}
      />
    </section>
  );
}
