// One email to many parents.
import { useState } from "react";
import { api } from "../api";
import { Form, useData } from "../ui";
import { options, type Course, type Teacher } from "./common";

export function Broadcast() {
  const [scope, setScope] = useState("all");
  const [teachers] = useData<Teacher[]>("school/teachers");
  const [courses] = useData<Course[]>("school/setup/courses");
  const targets = scope === "teacher" ? options(teachers, (t) => t.name) : options(courses, (c) => c.name_cs);
  return (
    <section>
      <h1>E-mail rodičům</h1>
      <label>
        Komu{" "}
        <select value={scope} onChange={(e) => setScope(e.target.value)}>
          <option value="all">celé škole</option>
          <option value="teacher">rodičům žáků jednoho učitele</option>
          <option value="course">rodičům žáků jednoho kurzu</option>
        </select>
      </label>
      <Form
        key={scope}
        fields={[
          ...(scope === "all" ? [] : [{ name: "id", label: scope === "teacher" ? "Učitel" : "Kurz", type: "select" as const, options: targets }]),
          { name: "subject", label: "Předmět" },
          { name: "body", label: "Text", type: "textarea" },
        ]}
        submit="Odeslat" onSubmit={(v) => api("POST", "school/broadcast", { ...v, scope })}
      />
    </section>
  );
}
