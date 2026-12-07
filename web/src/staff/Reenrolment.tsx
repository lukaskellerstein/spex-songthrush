// Confirmation for the next term.
import { api } from "../api";
import { Form, Table, useData } from "../ui";
import { day, termOptions, type Year } from "./common";

interface Round {
  id: string;
  deadline: string;
  answers: { id: string; student: string; course_cs: string; answer: string; unpaid: boolean }[];
}

const ANSWERS: Record<string, string> = {
  waiting: "neodpověděl", yes: "pokračuje", no: "nepokračuje", expired: "propadlo",
  conflict: "stejný čas nelze zachovat, domluvte jiný",
};

export function Reenrolment() {
  const [years] = useData<Year[]>("school/setup/years");
  const [rounds, reload] = useData<Round[]>("school/reenrolment");
  return (
    <section>
      <h1>Pokračování v dalším pololetí</h1>
      <Form
        fields={[
          { name: "from_term_id", label: "Ze kterého pololetí", type: "select", options: termOptions(years) },
          { name: "term_id", label: "Do kterého pololetí", type: "select", options: termOptions(years) },
          { name: "deadline", label: "Potvrdit do (včetně)", type: "date" },
        ]}
        submit="Spustit potvrzování" done={reload}
        onSubmit={(v) => api("POST", "school/reenrolment", v)}
      />
      {rounds?.map((r) => (
        <div key={r.id}>
          <h2>Potvrdit do {day(r.deadline)}</h2>
          <Table head={["Žák", "Kurz", "Odpověď", "Platby"]}
            rows={r.answers.map((a) => [a.student, a.course_cs, ANSWERS[a.answer],
              a.unpaid ? <strong key="u">faktura přes 30 dní po splatnosti</strong> : ""])} />
        </div>
      ))}
    </section>
  );
}
