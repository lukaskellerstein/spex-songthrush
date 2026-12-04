// A teacher's own lessons: marks, notes and cancelling.
import { useState } from "react";
import { api } from "../api";
import { KIND_CS, STATUS_CS, type Lesson } from "../lessons";
import { Act, Form, Table, useData } from "../ui";
import { day } from "./common";

export const MARKS: [string, string][] = [["attended", "přišel"], ["excused", "omluven"], ["not_excused", "neomluven"]];

export function LessonDetail({ lesson, reload }: { lesson: Lesson; reload: () => void }) {
  const path = `school/lessons/${lesson.id}`;
  return (
    <div>
      <h2>{lesson.course_cs}, {day(lesson.date)} {lesson.start} {STATUS_CS[lesson.status]}</h2>
      {lesson.students.map((s) => (
        <div key={s.student_id}>
          <h3>{s.name}{s.excused_at ? " (rodič omluvil)" : ""}</h3>
          <Form
            reset={false}
            fields={[
              { name: "mark", label: "Docházka", type: "select", options: MARKS, value: s.mark, optional: true },
              { name: "note", label: "Poznámka pro žáka (rodiče ji vidí)", type: "textarea", value: s.note, optional: true },
            ]}
            submit="Uložit" done={reload}
            onSubmit={(v) => api("PUT", `${path}/students/${s.student_id}`,
              { note: v.note ?? "", ...(v.mark !== s.mark ? { mark: v.mark } : {}) })}
          />
        </div>
      ))}
      {lesson.status === "planned" ? (
        <Act label="Zrušit lekci (učitel)" done={reload} run={() => api("POST", `${path}/cancel`, { by: "teacher" })} />
      ) : (
        <Act label="Vrátit zrušení" done={reload} run={() => api("POST", `${path}/restore`)} />
      )}
    </div>
  );
}

export function MyLessons() {
  const [lessons, reload] = useData<Lesson[]>("school/my/lessons");
  const [id, setId] = useState("");
  const chosen = lessons?.find((l) => l.id === id);
  return (
    <section>
      <h1>Moje lekce</h1>
      {chosen && <LessonDetail key={chosen.id} lesson={chosen} reload={reload} />}
      <Table
        head={["Datum", "Čas", "Kurz", "Učebna", "Žáci", "Stav", ""]}
        rows={lessons?.map((l) => [day(l.date), `${l.start}–${l.end}`, `${l.course_cs} ${KIND_CS[l.kind]}`,
          `${l.room}, ${l.building}`,
          l.students.map((s) => `${s.name}${s.mark ? ` (${MARKS.find((m) => m[0] === s.mark)?.[1]})` : ""}`).join(", "),
          STATUS_CS[l.status], <button key="x" onClick={() => setId(l.id)}>Otevřít</button>])}
      />
    </section>
  );
}
