// Free times for make-up lessons.
import { api } from "../api";
import type { Lesson } from "../lessons";
import { Act, Form, Table, useData } from "../ui";
import { day, options, type Building, type Course, type Teacher } from "./common";

export function MakeupTimes({ office }: { office: boolean }) {
  const [times, reload] = useData<Lesson[]>("school/makeup-times");
  const [courses] = useData<Course[]>("school/setup/courses");
  const [buildings] = useData<Building[]>("school/setup/buildings");
  const [teachers] = useData<Teacher[]>(office ? "school/teachers" : null);
  const rooms = (buildings ?? []).flatMap((b) => b.rooms.map((r) => [r.id, `${r.name} (${b.name})`] as [string, string]));
  return (
    <section>
      <h1>Volné časy pro náhradní lekce</h1>
      <Table
        head={["Datum", "Čas", "Kurz", "Učitel", "Učebna", ""]}
        rows={times?.map((x) => [day(x.date), `${x.start}–${x.end}`, x.course_cs, x.teacher, x.room,
          <Act key="x" label="Smazat" done={reload} run={() => api("DELETE", `school/makeup-times/${x.id}`)} />])}
      />
      <h2>Nabídnout čas</h2>
      <Form
        fields={[
          ...(office ? [{ name: "teacher_id", label: "Učitel", type: "select" as const, options: options(teachers, (t) => t.name) }] : []),
          { name: "course_id", label: "Kurz", type: "select", options: options(courses?.filter((c) => c.kind === "individual"), (c) => c.name_cs) },
          { name: "room_id", label: "Učebna", type: "select", options: rooms },
          { name: "date", label: "Datum", type: "date" },
          { name: "start", label: "Začátek", type: "time" },
          { name: "minutes", label: "Délka", type: "select", options: [["30", "30"], ["45", "45"], ["60", "60"]] },
        ]}
        submit="Nabídnout" done={reload}
        onSubmit={(v) => api("POST", "school/makeup-times", { ...v, minutes: Number(v.minutes) })}
      />
    </section>
  );
}
