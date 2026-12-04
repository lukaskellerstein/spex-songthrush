// A teacher's own students: how to reach their parents, and the teacher's notes.
import { Table, useData } from "../ui";
import { day } from "./common";

interface MyStudent {
  student_id: string;
  name: string;
  parents: { name: string; phone: string; email: string }[];
  notes: { date: string; note: string }[];
}

export function MyStudents() {
  const [students] = useData<MyStudent[]>("school/my/students");
  return (
    <section>
      <h1>Moji žáci</h1>
      <Table
        head={["Žák", "Rodiče", "Poznámky"]}
        rows={students?.map((s) => [s.name,
          s.parents.map((p) => <div key={p.email}>{p.name}, {p.phone}, <a href={`mailto:${p.email}`}>{p.email}</a></div>),
          s.notes.map((n, i) => <div key={i}>{day(n.date)}: {n.note}</div>)])}
      />
    </section>
  );
}
