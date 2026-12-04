// A teacher's own lessons.
import { KIND_CS, STATUS_CS, type Lesson } from "../lessons";
import { Table, useData } from "../ui";
import { day } from "./common";

export function MyLessons() {
  const [lessons] = useData<Lesson[]>("school/my/lessons");
  return (
    <section>
      <h1>Moje lekce</h1>
      <Table
        head={["Datum", "Čas", "Kurz", "Učebna", "Žáci", "Stav"]}
        rows={lessons?.map((l) => [day(l.date), `${l.start}–${l.end}`, `${l.course_cs} ${KIND_CS[l.kind]}`,
          `${l.room}, ${l.building}`, l.students.map((s) => s.name).join(", "), STATUS_CS[l.status]])}
      />
    </section>
  );
}
