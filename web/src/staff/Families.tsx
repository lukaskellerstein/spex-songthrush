// The office's list of families.
import { useState } from "react";
import { api } from "../api";
import { Act, Form, Table, useData, type Field, type Values } from "../ui";
import { day } from "./common";

export interface Student {
  id: string;
  first_name: string;
  last_name: string;
  birth_date: string;
  photo_consent: boolean | null;
}
export interface Family {
  id: string;
  name: string;
  language: "cs" | "en";
  parents: { id: string; name: string; email: string; phone: string }[];
  students: Student[];
  left_on: string | null;
}

const familyFields = (f?: Family): Field[] => [
  { name: "name", label: "Příjmení rodiny", value: f?.name },
  { name: "language", label: "Jazyk", type: "select", options: [["cs", "čeština"], ["en", "angličtina"]], value: f?.language ?? "cs" },
  ...[0, 1].flatMap((i): Field[] => [
    { name: `name${i}`, label: `Rodič ${i + 1}: jméno`, value: f?.parents[i]?.name, optional: i === 1 },
    { name: `email${i}`, label: `Rodič ${i + 1}: e-mail`, type: "email", value: f?.parents[i]?.email, optional: i === 1 },
    { name: `phone${i}`, label: `Rodič ${i + 1}: telefon`, value: f?.parents[i]?.phone, optional: true },
  ]),
];

const body = (v: Values, f?: Family) => ({
  name: v.name,
  language: v.language,
  parents: [0, 1]
    .filter((i) => v[`email${i}`])
    .map((i) => ({ id: f?.parents[i]?.id, name: v[`name${i}`] || v.name, email: v[`email${i}`], phone: v[`phone${i}`] ?? "" })),
  students: f?.students ?? [],
});

const studentFields: Field[] = [
  { name: "first_name", label: "Jméno" },
  { name: "last_name", label: "Příjmení" },
  { name: "birth_date", label: "Datum narození", type: "date" },
];

function Detail({ family, reload }: { family: Family; reload: () => void }) {
  return (
    <div>
      <h2>Rodina {family.name}</h2>
      <Table
        head={["Žák", "Narození", "Focení na koncertech"]}
        rows={family.students.map((s) => [`${s.first_name} ${s.last_name}`, day(s.birth_date),
          s.photo_consent === null ? "neodpovězeno" : s.photo_consent ? "ano" : "ne"])}
      />
      <h3>Přidat žáka (dospělý žák je rodina o jednom)</h3>
      <Form fields={studentFields} submit="Přidat žáka" done={reload}
        onSubmit={(v) => api("PUT", `school/families/${family.id}`, { ...family, students: [...family.students, v] })} />
      <h3>Odchod ze školy</h3>
      {family.left_on ? (
        <p>
          Rodina odešla {day(family.left_on)}. Rok po odchodu se její údaje smažou, faktury zůstanou.{" "}
          <Act label="Vzít zpět" done={reload} run={() => api("POST", `school/families/${family.id}/left`, { date: null })} />
        </p>
      ) : (
        <Form
          fields={[{ name: "date", label: "Datum odchodu (údaje se smažou za rok)", type: "date" }]}
          submit="Označit, že rodina odešla" done={reload}
          onSubmit={(v) => api("POST", `school/families/${family.id}/left`, v)}
        />
      )}
      <h3>Upravit rodinu</h3>
      <Form fields={familyFields(family)} submit="Uložit rodinu" reset={false} done={reload}
        onSubmit={(v) => api("PUT", `school/families/${family.id}`, body(v, family))} />
    </div>
  );
}

export function Families() {
  const [query, setQuery] = useState("");
  const [families, reload] = useData<Family[]>(`school/families?q=${encodeURIComponent(query)}`);
  const [id, setId] = useState("");
  const chosen = families?.find((f) => f.id === id);
  return (
    <section>
      <h1>Rodiny</h1>
      <label>
        Hledat <input value={query} onChange={(e) => setQuery(e.target.value)} />
      </label>
      <Table
        head={["Rodina", "Rodiče", "Žáci", ""]}
        rows={families?.map((f) => [f.name, f.parents.map((p) => p.email).join(", "), f.students.map((s) => s.first_name).join(", "),
          <button key="x" onClick={() => setId(f.id)}>Otevřít</button>])}
      />
      {chosen && <Detail key={chosen.id} family={chosen} reload={reload} />}
      <h2>Nová rodina</h2>
      <Form fields={familyFields()} submit="Založit rodinu" done={reload}
        onSubmit={(v) => api("POST", "school/families", body(v))} />
    </section>
  );
}
