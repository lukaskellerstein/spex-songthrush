// The office's week, and placing students on weekly times.
import { useState } from "react";
import { api } from "../api";
import { KIND_CS, STATUS_CS, type Lesson } from "../lessons";
import { Act, Form, Table, useData, type Field, type Values } from "../ui";
import { day, DAY_OPTIONS, DAYS, options, termOptions, type Building, type Course, type Teacher, type Year } from "./common";
import type { Family } from "./Families";
import { LessonDetail } from "./MyLessons";

export interface Slot {
  id: string;
  course_cs: string;
  course_kind: string;
  teacher: string;
  weekday: number;
  start: string;
  minutes: number;
  places: { id: string; student: string; start_date: string; status: string }[];
}

export function useChoices() {
  const [years] = useData<Year[]>("school/setup/years");
  const [courses] = useData<Course[]>("school/setup/courses");
  const [teachers] = useData<Teacher[]>("school/teachers");
  const [buildings] = useData<Building[]>("school/setup/buildings");
  const rooms = (buildings ?? []).flatMap((b) => b.rooms.map((r) => [r.id, `${r.name} (${b.name})`] as [string, string]));
  const slotFields: Field[] = [
    { name: "term_id", label: "Pololetí", type: "select", options: termOptions(years) },
    { name: "course_id", label: "Kurz", type: "select", options: options(courses, (c) => c.name_cs) },
    { name: "teacher_id", label: "Učitel", type: "select", options: options(teachers, (t) => t.name) },
    { name: "room_id", label: "Učebna", type: "select", options: rooms },
    { name: "weekday", label: "Den", type: "select", options: DAY_OPTIONS },
    { name: "start", label: "Začátek", type: "time" },
    { name: "minutes", label: "Délka (jen individuální: 30, 45, 60)", type: "number", optional: true },
  ];
  return { years, courses, teachers, rooms, slotFields };
}

export const slotBody = (v: Values) => ({
  term_id: v.term_id, course_id: v.course_id, teacher_id: v.teacher_id, room_id: v.room_id,
  weekday: Number(v.weekday), start: v.start, minutes: v.minutes,
});

export function studentOptions(families: Family[] | undefined) {
  return (families ?? []).flatMap((f) => f.students.map((s) => [s.id, `${s.last_name} ${s.first_name}`] as [string, string]));
}

export function Timetable() {
  const { years, teachers, rooms, courses, slotFields } = useChoices();
  const [families] = useData<Family[]>("school/families");
  const [weekOf, setWeek] = useState(new Date().toISOString().slice(0, 10));
  const [teacher, setTeacher] = useState("");
  const [room, setRoom] = useState("");
  const [term, setTerm] = useState("");
  const currentTerm = term || termOptions(years)[0]?.[0] || "";
  const [lessons, reloadWeek] = useData<Lesson[]>(`school/timetable?week_of=${weekOf}&teacher_id=${teacher}&room_id=${room}`);
  const [slots, reloadSlots] = useData<Slot[]>(currentTerm ? `school/slots?term_id=${currentTerm}` : null);
  const [openId, setOpen] = useState("");
  const open = lessons?.find((l) => l.id === openId);
  const reload = () => {
    reloadWeek();
    reloadSlots();
  };
  const groups = (slots ?? []).filter((s) => s.course_kind === "group");
  return (
    <section>
      <h1>Rozvrh</h1>
      <label>Týden <input type="date" value={weekOf} onChange={(e) => setWeek(e.target.value)} /></label>
      <label>Učitel <select value={teacher} onChange={(e) => setTeacher(e.target.value)}>
        <option value="">všichni</option>{teachers?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
      </select></label>
      <label>Učebna <select value={room} onChange={(e) => setRoom(e.target.value)}>
        <option value="">všechny</option>{rooms.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select></label>
      <Table
        head={["Datum", "Čas", "Kurz", "Učitel", "Učebna", "Žáci", "Stav", ""]}
        rows={lessons?.map((l) => [day(l.date), `${l.start}–${l.end}`, `${l.course_cs} ${KIND_CS[l.kind]}`, l.teacher,
          `${l.room}, ${l.building}`, l.students.map((s) => s.name).join(", "), STATUS_CS[l.status],
          <button key="x" onClick={() => setOpen(l.id)}>Otevřít</button>])}
      />
      {open && (
        <div key={open.id}>
          <LessonDetail lesson={open} reload={reload} />
          {open.status === "planned" ? (
            <Act label="Zrušit lekci (škola)" done={reload} run={() => api("POST", `school/lessons/${open.id}/cancel`, { by: "school" })} />
          ) : open.course_kind === "group" && (
            <>
              <h3>Přesunout skupinovou lekci</h3>
              <Form
                fields={[
                  { name: "date", label: "Nové datum", type: "date" },
                  { name: "start", label: "Začátek", type: "time" },
                  { name: "room_id", label: "Učebna", type: "select", options: rooms, value: open.room_id },
                ]}
                submit="Přesunout" done={reload}
                onSubmit={(v) => api("POST", `school/lessons/${open.id}/move`, v)}
              />
            </>
          )}
        </div>
      )}
      <h2>Umístit žáka</h2>
      <Form
        fields={[
          { name: "student_id", label: "Žák", type: "select", options: studentOptions(families) },
          { name: "start_date", label: "Od data (jinak od začátku / ode dneška)", type: "date", optional: true },
          ...slotFields,
        ]}
        submit="Umístit" done={reload}
        onSubmit={(v) => api("POST", "school/places", { student_id: v.student_id, start_date: v.start_date, slot: slotBody(v) })}
      />
      <h2>Nová skupina</h2>
      <Form
        fields={slotFields.filter((f) => f.name !== "minutes").map((f) => f.name === "course_id"
          ? { ...f, options: options(courses?.filter((c) => c.kind === "group"), (c) => c.name_cs) } : f)}
        submit="Založit skupinu" done={reload}
        onSubmit={(v) => api("POST", "school/slots", slotBody({ ...v, minutes: null }))}
      />
      <h2>Přidat žáka do skupiny</h2>
      <Form
        fields={[
          { name: "slot_id", label: "Skupina", type: "select", options: options(groups, (s) => `${s.course_cs}, ${DAYS[s.weekday]} ${s.start} (${s.places.length})`) },
          { name: "student_id", label: "Žák", type: "select", options: studentOptions(families) },
          { name: "start_date", label: "Od data", type: "date", optional: true },
        ]}
        submit="Přidat do skupiny" done={reload}
        onSubmit={(v) => api("POST", "school/places", v)}
      />
      <h2>Místa v pololetí</h2>
      <label>Pololetí <select value={currentTerm} onChange={(e) => setTerm(e.target.value)}>
        {termOptions(years).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select></label>
      <Table
        head={["Žák", "Kurz", "Učitel", "Kdy", "Od", "Ukončit"]}
        rows={slots?.flatMap((s) => s.places.map((p) => [
          `${p.student}${p.status === "held" ? " (rezervace)" : ""}`, s.course_cs, s.teacher, `${DAYS[s.weekday]} ${s.start}, ${s.minutes} min`, day(p.start_date),
          p.status === "active" && <Act key="x" label="Ukončit ode dneška" done={reload}
            run={() => api("POST", `school/places/${p.id}/end`, { end_date: new Date().toISOString().slice(0, 10) })} />,
        ]))}
      />
    </section>
  );
}
