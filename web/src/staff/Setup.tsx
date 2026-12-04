// Rooms, the school year, courses and prices.
import { useState } from "react";
import { api } from "../api";
import { Act, Form, Table, useData } from "../ui";
import { day, DAY_OPTIONS, DAYS, options, type Building, type Course, type Year } from "./common";

export function Rooms() {
  const [buildings, reload] = useData<Building[]>("school/setup/buildings");
  const names = options(buildings, (b) => b.name);
  return (
    <section>
      <h1>Budovy a učebny</h1>
      {buildings?.map((b) => (
        <div key={b.id}>
          <h2>{b.name}</h2>
          <p>
            Otevřeno: {b.hours.map((h) => `${DAYS[h.weekday]} ${h.start}–${h.end}`).join(", ") || "nezadáno"}
          </p>
          <Table
            head={["Učebna", "Míst", "Klavír", "Křídlo", "Bicí"]}
            rows={b.rooms.map((r) => [r.name, r.capacity, r.has_piano ? "ano" : "", r.has_grand ? "ano" : "", r.is_drum ? "ano" : ""])}
          />
        </div>
      ))}
      <h2>Nová budova</h2>
      <Form fields={[{ name: "name", label: "Název" }]} submit="Přidat budovu" done={reload}
        onSubmit={(v) => api("POST", "school/setup/buildings", v)} />
      <h2>Nová učebna</h2>
      <Form
        fields={[
          { name: "building_id", label: "Budova", type: "select", options: names },
          { name: "name", label: "Název" },
          { name: "capacity", label: "Počet míst", type: "number" },
          { name: "has_piano", label: "Je tam klavír", type: "checkbox" },
          { name: "has_grand", label: "Je to křídlo", type: "checkbox" },
          { name: "is_drum", label: "Bicí učebna", type: "checkbox" },
        ]}
        submit="Přidat učebnu" done={reload}
        onSubmit={(v) => api("POST", "school/setup/rooms", v)}
      />
      <h2>Otevírací doba (stejná pro vybrané dny)</h2>
      <Form
        fields={[
          { name: "building_id", label: "Budova", type: "select", options: names },
          { name: "from", label: "Od dne", type: "select", options: DAY_OPTIONS },
          { name: "to", label: "Do dne", type: "select", options: DAY_OPTIONS },
          { name: "start", label: "Od", type: "time" },
          { name: "end", label: "Do", type: "time" },
        ]}
        submit="Uložit otevírací dobu" done={reload}
        onSubmit={(v) => {
          const from = Number(v.from);
          const to = Number(v.to);
          const kept = buildings?.find((b) => b.id === v.building_id)?.hours ?? [];
          const days = kept.filter((h) => h.weekday < from || h.weekday > to);
          for (let d = from; d <= to; d++) days.push({ weekday: d, start: String(v.start), end: String(v.end) });
          return api("PUT", `school/setup/buildings/${v.building_id}/hours`, days);
        }}
      />
    </section>
  );
}

export function SchoolYears() {
  const [years, reload] = useData<Year[]>("school/setup/years");
  return (
    <section>
      <h1>Školní rok</h1>
      {years?.map((y) => (
        <div key={y.id}>
          <h2>{y.name}</h2>
          <p>{y.terms.map((t) => `${t.number}. pololetí ${day(t.start)} – ${day(t.end)}`).join("; ")}</p>
          <Table
            head={["Volno", "Od", "Do", ""]}
            rows={y.closures.map((c) => [c.name, day(c.start), day(c.end),
              <Act key="x" label="Smazat" done={reload} run={() => api("DELETE", `school/setup/closures/${c.id}`)} />])}
          />
        </div>
      ))}
      <h2>Přidat prázdniny nebo volno</h2>
      <Form
        fields={[
          { name: "year", label: "Školní rok", type: "select", options: options(years, (y) => y.name) },
          { name: "name", label: "Název" },
          { name: "start", label: "Od", type: "date" },
          { name: "end", label: "Do (včetně)", type: "date" },
        ]}
        submit="Přidat volno" done={reload}
        onSubmit={({ year, ...v }) => api("POST", `school/setup/years/${year}/closures`, v)}
      />
      <h2>Nový školní rok</h2>
      <p>Státní svátky se doplní samy. Prázdniny přidejte výše.</p>
      <Form
        fields={[
          { name: "name", label: "Označení (např. 2027/28)" },
          { name: "term1_start", label: "1. pololetí od", type: "date" },
          { name: "term1_end", label: "1. pololetí do", type: "date" },
          { name: "term2_start", label: "2. pololetí od", type: "date" },
          { name: "term2_end", label: "2. pololetí do", type: "date" },
        ]}
        submit="Založit rok" done={reload}
        onSubmit={(v) => api("POST", "school/setup/years", v)}
      />
    </section>
  );
}

interface Price {
  price_group: string;
  minutes: number;
  amount: number;
}

export function Courses({ director }: { director: boolean }) {
  const [courses, reload] = useData<Course[]>("school/setup/courses");
  const [years] = useData<Year[]>("school/setup/years");
  const [year, setYear] = useState("");
  const current = year || years?.at(-1)?.id || "";
  const [prices, reloadPrices] = useData<Price[]>(current ? `school/setup/years/${current}/prices` : null);
  const groups = new Map<string, string>([["individual", "Individuální lekce"]]);
  courses?.filter((c) => c.kind === "group").forEach((c) => groups.set(c.price_group, c.name_cs));
  return (
    <section>
      <h1>Kurzy a ceník</h1>
      <Table
        head={["Kurz", "Druh", "Délka", "Nejvýš", "Věk"]}
        rows={courses?.map((c) => [c.name_cs, c.kind === "group" ? "skupinový" : "individuální",
          c.minutes ? `${c.minutes} min` : "30/45/60 min", c.size_limit ?? "", c.kind === "group" ? `${c.min_age}–${c.max_age}` : ""])}
      />
      <h2>Ceny za pololetí (Kč)</h2>
      <label>
        Školní rok{" "}
        <select value={current} onChange={(e) => setYear(e.target.value)}>
          {years?.map((y) => <option key={y.id} value={y.id}>{y.name}</option>)}
        </select>
      </label>
      <Table head={["Položka", "Délka", "Cena"]}
        rows={prices?.map((p) => [groups.get(p.price_group) ?? p.price_group, `${p.minutes} min`, `${p.amount} Kč`])} />
      {director && current && (
        <Form
          fields={[
            { name: "price_group", label: "Položka", type: "select", options: [...groups] },
            { name: "minutes", label: "Délka v minutách", type: "number" },
            { name: "amount", label: "Cena v Kč", type: "number" },
          ]}
          submit="Uložit cenu" done={reloadPrices}
          onSubmit={(v) => api("PUT", `school/setup/years/${current}/prices`, v)}
        />
      )}
      <h2>Nový kurz</h2>
      <Form
        fields={[
          { name: "kind", label: "Druh", type: "select", options: [["individual", "individuální"], ["group", "skupinový"]] },
          { name: "name_cs", label: "Název česky" },
          { name: "name_en", label: "Název anglicky" },
          { name: "instrument", label: "Nástroj (individuální)", type: "select", optional: true,
            options: [["piano", "klavír"], ["violin", "housle"], ["cello", "violoncello"], ["guitar", "kytara"], ["flute", "flétna"], ["drums", "bicí"], ["singing", "zpěv"]] },
          { name: "price_group", label: "Cenová skupina (skupinový, nepovinné)", optional: true },
          { name: "minutes", label: "Délka v minutách (skupinový)", type: "number", optional: true },
          { name: "size_limit", label: "Nejvýš žáků", type: "number", optional: true },
          { name: "min_age", label: "Věk od", type: "number", optional: true },
          { name: "max_age", label: "Věk do", type: "number", optional: true },
        ]}
        submit="Přidat kurz" done={reload}
        onSubmit={(v) => api("POST", "school/setup/courses", v)}
      />
    </section>
  );
}
