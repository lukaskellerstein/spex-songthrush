// What teachers teach and when they can teach.
import { useState } from "react";
import { api } from "../api";
import { Act, Form, Table, useData } from "../ui";
import { DAY_OPTIONS, DAYS, options, type Building, type Course, type Teacher } from "./common";

function HoursEditor({ id }: { id: string }) {
  const [teacher, reload] = useData<Teacher>(`school/teachers/${id}`);
  const [buildings] = useData<Building[]>("school/setup/buildings");
  if (!teacher) return null;
  const name = (b?: string) => buildings?.find((x) => x.id === b)?.name ?? "";
  const save = (hours: Teacher["hours"]) =>
    api("PUT", `school/teachers/${id}/hours`, hours.map(({ building_id, weekday, start, end }) => ({ building_id, weekday, start, end })));
  return (
    <>
      <Table
        head={["Den", "Od", "Do", "Budova", ""]}
        rows={teacher.hours.map((h, i) => [DAYS[h.weekday], h.start, h.end, name(h.building_id),
          <Act key="x" label="Smazat" done={reload} run={() => save(teacher.hours.filter((_, j) => j !== i))} />])}
      />
      <Form
        fields={[
          { name: "building_id", label: "Budova", type: "select", options: options(buildings, (b) => b.name) },
          { name: "weekday", label: "Den", type: "select", options: DAY_OPTIONS },
          { name: "start", label: "Od", type: "time" },
          { name: "end", label: "Do", type: "time" },
        ]}
        submit="Přidat hodiny" done={reload}
        onSubmit={(v) => save([...teacher.hours, { building_id: String(v.building_id), weekday: Number(v.weekday), start: String(v.start), end: String(v.end) }])}
      />
    </>
  );
}

export function MyHours() {
  return (
    <section>
      <h1>Kdy můžu učit</h1>
      <HoursEditor id="me" />
    </section>
  );
}

function Teaches({ teacher, reload }: { teacher: Teacher; reload: () => void }) {
  const [courses] = useData<Course[]>("school/setup/courses");
  const [buildings] = useData<Building[]>("school/setup/buildings");
  const save = (teaches: Teacher["teaches"]) => api("PUT", `school/teachers/${teacher.id}/courses`, teaches);
  return (
    <>
      <Table
        head={["Kurz", "Budova", ""]}
        rows={teacher.teaches.map((t, i) => [
          courses?.find((c) => c.id === t.course_id)?.name_cs, buildings?.find((b) => b.id === t.building_id)?.name,
          <Act key="x" label="Smazat" done={reload} run={() => save(teacher.teaches.filter((_, j) => j !== i))} />])}
      />
      <Form
        fields={[
          { name: "course_id", label: "Kurz", type: "select", options: options(courses, (c) => c.name_cs) },
          { name: "building_id", label: "Budova", type: "select", options: options(buildings, (b) => b.name) },
        ]}
        submit="Přidat kurz učiteli" done={reload}
        onSubmit={(v) => save([...teacher.teaches, { course_id: String(v.course_id), building_id: String(v.building_id) }])}
      />
    </>
  );
}

export function Teachers() {
  const [teachers, reload] = useData<Teacher[]>("school/teachers");
  const [id, setId] = useState("");
  const chosen = teachers?.find((t) => t.id === id);
  return (
    <section>
      <h1>Učitelé</h1>
      <label>
        Učitel{" "}
        <select value={id} onChange={(e) => setId(e.target.value)}>
          <option value="">— vyberte —</option>
          {teachers?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
        </select>
      </label>
      {chosen && (
        <div key={chosen.id}>
          <h2>Nemoc: zrušit všechny lekce</h2>
          <Form
            fields={[{ name: "first", label: "Od", type: "date" }, { name: "last", label: "Do (včetně)", type: "date" }]}
            submit="Zrušit lekce" onSubmit={(v) => api("POST", `school/teachers/${chosen.id}/ill`, v)}
          />
          <h2>Učí</h2>
          <Teaches teacher={chosen} reload={reload} />
          <h2>Může učit</h2>
          <HoursEditor id={chosen.id} />
        </div>
      )}
    </section>
  );
}
