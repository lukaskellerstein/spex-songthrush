/** The screens for audit findings 17 and 25; each test names its finding. */
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Invoice } from "../api/billing";
import type { StaffLesson, TrialLesson } from "../api/lessons";
import { fakeApi, me, renderAt, type Call } from "./server";

afterEach(() => vi.useRealTimers());

const path = () => screen.getByTestId("path").textContent;
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const expanded = (name: string | RegExp) => button(name).getAttribute("aria-expanded");
const now = (moment = "2026-09-09T10:00:00Z") => vi.useFakeTimers({ toFake: ["Date"], now: new Date(moment) });

// --- finding 17: the menu ------------------------------------------------------------------

const OFFICE = [
  "numbers", "timetable", "concerts", "cancellations", "to-move", "reenrolment", "applications", "waiting",
  "groups", "families", "messages", "sent", "invoices", "bank", "unpaid", "money-back", "instruments", "pay",
  "rates", "year", "buildings", "courses", "teachers", "accounts", "password",
].map((page) => `/office/${page}`);
const GROUPS = ["Výuka", "Žáci a rodiny", "Zprávy", "Peníze", "Nastavení"];

const hrefs = () =>
  within(screen.getByRole("navigation"))
    .getAllByRole("link", { hidden: true })
    .map((link) => link.getAttribute("href"));

async function office(at = "/office", role: "office" | "director" = "office") {
  fakeApi(me(role));
  renderAt(at);
  await screen.findByRole("button", { name: "Menu" });
}

describe("finding 17: the office menu", () => {
  it("finding 17: keeps every destination, grouped, and the director's way back", async () => {
    await office("/office", "director");
    expect(hrefs().sort()).toEqual(["/office", ...OFFICE, "/director"].sort());
    for (const name of GROUPS) expect(expanded(name)).toBe("false");
    expect(screen.queryByRole("link", { name: "Faktury" })).toBeNull();
    expect(screen.getByRole("link", { name: "Ředitel" }).getAttribute("href")).toBe("/director");
  });

  it("finding 17: on a phone opens by the Menu button, and closes on a link or Escape", async () => {
    await office();
    expect(expanded("Menu")).toBe("false");
    await userEvent.click(button("Menu"));
    expect(expanded("Menu")).toBe("true");
    expect(screen.getByRole("navigation").classList.contains("open")).toBe(true);
    await userEvent.click(button("Peníze"));
    await userEvent.click(screen.getByRole("link", { name: "Faktury" }));
    expect(path()).toBe("/office/invoices");
    expect(expanded("Menu")).toBe("false");
    expect(expanded("Peníze")).toBe("false");
    await userEvent.click(button("Menu"));
    // The link of the page one is on closes it too.
    await userEvent.click(button("Peníze"));
    await userEvent.click(screen.getByRole("link", { name: "Faktury" }));
    expect(expanded("Menu")).toBe("false");
    await userEvent.click(button("Menu"));
    await userEvent.keyboard("{Escape}");
    expect(expanded("Menu")).toBe("false");
    expect(document.activeElement).toBe(button("Menu"));
  });

  it("finding 17: opens one group at a time and marks the group of the current page", async () => {
    await office("/office/families/f1");
    expect(button("Žáci a rodiny").getAttribute("aria-current")).toBe("true");
    expect(button("Peníze").getAttribute("aria-current")).toBeNull();
    await userEvent.click(button("Výuka"));
    expect(screen.getByRole("link", { name: "Rozvrh" })).toBeTruthy();
    await userEvent.click(button("Peníze"));
    expect(expanded("Výuka")).toBe("false");
    expect(screen.queryByRole("link", { name: "Rozvrh" })).toBeNull();
    expect(screen.getByRole("link", { name: "Banka" })).toBeTruthy();
    await userEvent.click(screen.getByRole("main"));
    expect(expanded("Peníze")).toBe("false");
    await userEvent.click(button("Peníze"));
    await userEvent.keyboard("{Escape}");
    expect(expanded("Peníze")).toBe("false");
    expect(document.activeElement).toBe(button("Peníze"));
    await userEvent.click(button("Peníze"));
    await userEvent.click(button("Peníze"));
    expect(expanded("Peníze")).toBe("false");
  });
});

// --- finding 17: the timetable -------------------------------------------------------------

const lesson = (id: string, date: string, name: string, change: Partial<StaffLesson> = {}, mark?: "excused") => ({
  id,
  date,
  start: "15:00",
  minutes: 45,
  kind: "individual",
  origin: "regular",
  status: "scheduled",
  cancelled_by: null,
  course: { id: "c1", name_cs: "Housle 45 min", name_en: "Violin 45 min", minutes: 45 },
  teacher_id: "t1",
  teacher_name: "Petr Dvořák",
  room_id: "r1",
  room: "Malá",
  building_id: "b1",
  building: "Hlavní",
  started: true,
  locked: false,
  students: [
    { student_id: "s1", name, phone: "111", email: "a@x.test", mark: mark ?? null, note: "", marked_by: null },
  ],
  ...change,
});

const trial: TrialLesson = {
  id: "tr1",
  date: "2026-09-08",
  start: "16:00",
  minutes: 45,
  teacher_id: "t1",
  teacher_name: "Petr Dvořák",
  room_id: "r1",
  room: "Malá",
  building: "Hlavní",
  building_id: "b1",
  course_name: "Housle",
  student: { student_id: "s9", name: "Zkouška", phone: "999", email: "z@x.test" },
  started: true,
};

const teachers = [
  { id: "t1", name: "Petr Dvořák", email: "p@x.test", active: true, instruments: ["violin"], availability: [] },
];
const buildings = [{ id: "b1", name: "Hlavní", hours: [], rooms: [{ id: "r1", building_id: "b1", name: "Malá" }] }];
const WEEK = "from=2026-09-07&to=2026-09-13";
const NEXT = "from=2026-09-14&to=2026-09-20";

const setup = (week: unknown[], extra = {}) => ({
  "GET /school/teachers": { body: teachers },
  "GET /school/buildings": { body: buildings },
  "GET /school/attention": { body: { inactive_teacher: [], clashes: [] } },
  "GET /school/unmarked": { body: { total: 0, weeks: [] } },
  [`GET /school/lessons?${WEEK}`]: { body: week },
  [`GET /school/trials?${WEEK}`]: { body: [] },
  ...extra,
});

async function timetable(role: "office" | "teacher", routes: Parameters<typeof fakeApi>[1]) {
  now();
  const calls = fakeApi(me(role), routes);
  renderAt(`/${role}/timetable`);
  await screen.findByRole("heading", { name: "Rozvrh" });
  await waitFor(() => expect(screen.queryByText("Načítání…")).toBeNull());
  return calls;
}

const cards = () => screen.queryAllByRole("region").map((region) => region.getAttribute("aria-label")!);
const names = () => cards().map((title) => title.split(", ").pop());
const asked = (calls: Call[], start: string) => calls.filter((c) => c.path.startsWith(start)).map((c) => c.path);

describe("finding 17: the timetable", () => {
  it("finding 17: shows one weekday's lessons and trials, also after the week changes", async () => {
    await timetable(
      "teacher",
      setup([lesson("l1", "2026-09-07", "Anna"), lesson("l2", "2026-09-08", "Bára")], {
        [`GET /school/trials?${WEEK}`]: { body: [trial] },
        [`GET /school/lessons?${NEXT}`]: {
          body: [lesson("l3", "2026-09-14", "Cyril"), lesson("l4", "2026-09-15", "Dana")],
        },
        [`GET /school/trials?${NEXT}`]: { body: [] },
      }),
    );
    expect(names()).toEqual(["Anna", "Bára", "Zkouška"]);
    await userEvent.selectOptions(screen.getByLabelText("Den"), "Úterý");
    expect(names()).toEqual(["Bára", "Zkouška"]);
    await userEvent.click(button("Další týden"));
    await waitFor(() => expect(names()).toEqual(["Dana"]));
    await userEvent.selectOptions(screen.getByLabelText("Den"), "Pátek");
    expect(names()).toEqual([]);
    expect(screen.getByText("V tento den nejsou žádné lekce.")).toBeTruthy();
  });

  it("finding 17: keeps the teacher, building and room filters together with the day", async () => {
    const query = `${WEEK}&building_id=b1&room_id=r1&teacher_id=t1`;
    const calls = await timetable(
      "office",
      setup([lesson("l1", "2026-09-07", "Anna")], {
        [`GET /school/lessons?${WEEK}&teacher_id=t1`]: { body: [] },
        [`GET /school/lessons?${WEEK}&teacher_id=t1&building_id=b1&room_id=`]: { body: [] },
      }),
    );
    // On a phone the filters are behind a button that says how many are chosen.
    await userEvent.selectOptions(screen.getByLabelText("Den"), "Pondělí");
    expect(expanded("Filtry (1)")).toBe("false");
    await userEvent.click(button("Filtry (1)"));
    expect(expanded("Filtry (1)")).toBe("true");
    await userEvent.selectOptions(await screen.findByLabelText("Učitel"), "t1");
    await userEvent.selectOptions(screen.getByLabelText("Budova"), "b1");
    await userEvent.selectOptions(screen.getByLabelText("Učebna"), "r1");
    expect(button("Filtry (4)")).toBeTruthy();
    const sorted = (value: string) => value.split("?")[1].split("&").sort().join("&");
    await waitFor(() => {
      for (const start of ["/school/lessons?", "/school/trials?"])
        expect(sorted(asked(calls, start).at(-1)!)).toBe(sorted(`?${query}`));
      expect(sorted(asked(calls, "/school/unmarked").at(-1)!)).toBe("building_id=b1&room_id=r1&teacher_id=t1");
    });
    expect((screen.getByLabelText("Den") as HTMLSelectElement).value).toBe("0");
  });

  it.each(["office", "teacher"] as const)(
    "finding 17: badges an unmarked lesson and lists the weeks for the %s",
    async (role) => {
      const old = "from=2026-08-31&to=2026-09-06";
      await timetable(
        role,
        setup([lesson("l1", "2026-09-07", "Anna"), lesson("l2", "2026-09-08", "Bára", {}, "excused")], {
          "GET /school/unmarked": {
            body: { total: 3, weeks: [{ week: "2026-08-31", count: 2 }, { week: "2026-09-07", count: 1 }] },
          },
          [`GET /school/lessons?${old}`]: {
            body: [lesson("l0", "2026-09-01", "Ema"), lesson("l9", "2026-09-02", "Filip", {}, "excused")],
          },
          [`GET /school/trials?${old}`]: { body: [{ ...trial, date: "2026-09-02" }] },
          "PUT /school/lessons/l0/marks": { body: {} },
        }),
      );
      expect(within(screen.getByRole("region", { name: /Anna/ })).getByText("Neoznačeno")).toBeTruthy();
      expect(within(screen.getByRole("region", { name: /Bára/ })).queryByText("Neoznačeno")).toBeNull();
      const summary = within(screen.getByRole("region", { name: "Neoznačené lekce" }));
      expect(summary.getByText("Neoznačené lekce (3)")).toBeTruthy();
      await userEvent.selectOptions(screen.getByLabelText("Den"), "Pondělí");
      await userEvent.click(summary.getByRole("button", { name: /31\. 8\..*\(2\)/, hidden: true }));
      // That week, only what is unmarked, whatever day was chosen before.
      await waitFor(() => expect(screen.getByRole("region", { name: /Ema/ })).toBeTruthy());
      expect(screen.queryByRole("region", { name: /Filip|Zkouška/ })).toBeNull();
      expect((screen.getByLabelText("Jen neoznačené") as HTMLInputElement).checked).toBe(true);
      expect((screen.getByLabelText("Den") as HTMLSelectElement).value).toBe("");
    },
  );

  it("finding 17: counts again after a lesson is marked", async () => {
    let total = 1;
    const calls = await timetable(
      "teacher",
      setup([lesson("l1", "2026-09-07", "Anna")], {
        "GET /school/unmarked": () => ({
          body: { total, weeks: total ? [{ week: "2026-09-07", count: total }] : [] },
        }),
        "PUT /school/lessons/l1/marks": () => {
          total = 0;
          return { body: {} };
        },
      }),
    );
    expect(screen.getByRole("region", { name: "Neoznačené lekce" })).toBeTruthy();
    const card = within(screen.getByRole("region", { name: /Anna/ }));
    await userEvent.selectOptions(card.getByLabelText("Docházka"), "attended");
    await userEvent.click(card.getByRole("button", { name: "Uložit docházku", hidden: true }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Neoznačené lekce" })).toBeNull());
    expect(asked(calls, "/school/unmarked")).toHaveLength(2);
  });

  it("finding 17: badges nothing that is ahead, cancelled, marked, excused or locked", async () => {
    await timetable(
      "office",
      setup([
        lesson("l1", "2026-09-11", "Budoucí", { started: false }),
        lesson("l2", "2026-09-07", "Zrušená", { status: "cancelled", cancelled_by: "school" }),
        lesson("l3", "2026-09-07", "Omluvená", {}, "excused"),
        lesson("l4", "2026-09-07", "Uzavřená", { locked: true }),
      ]),
    );
    expect(names()).toHaveLength(4);
    expect(screen.queryByText("Neoznačeno")).toBeNull();
    expect(screen.queryByText(/Neoznačené lekce/)).toBeNull();
    await userEvent.click(screen.getByLabelText("Jen neoznačené"));
    expect(names()).toEqual([]);
    expect(screen.getByText("Pro tento výběr nejsou žádné neoznačené lekce.")).toBeTruthy();
  });
});

describe("found in the browser: badges", () => {
  // A space at the start of an inline block is not drawn, so it stands before the badge.
  const spaced = (badge: HTMLElement, label: string) => {
    expect(badge.textContent).toBe(label);
    expect(badge.previousSibling!.textContent).toBe(" ");
  };

  it("found in the browser: stands apart from a trial's time", async () => {
    await timetable("teacher", setup([], { [`GET /school/trials?${WEEK}`]: { body: [trial] } }));
    spaced(await screen.findByText("zkušební lekce"), "zkušební lekce");
  });

  it("found in the browser: stands apart from a trial pupil's name", async () => {
    const pupil = { student_id: "s9", name: "Adam", phone: "222", email: "a@x.test", notes: [], trial: true };
    fakeApi(me("teacher"), { "GET /school/teaching/students": { body: [pupil] } });
    renderAt("/teacher/students");
    spaced(await screen.findByText("zkušební lekce"), "zkušební lekce");
  });
});

// --- finding 17: invoices and pay ----------------------------------------------------------

const invoice = (n: number, family_name: string, due_on: string, state: "paid" | "unpaid"): Invoice => ({
  id: `i${n}`,
  number: `2026-000${n}`,
  family_id: `f${n}`,
  family_name,
  term_name_cs: "1. pololetí",
  term_name_en: "term 1",
  issued_on: "2026-08-18",
  due_on,
  total: 5400,
  variable_symbol: `2026000${n}`,
  paid: "0.00",
  outstanding: "5400.00",
  state,
});

async function invoices() {
  now();
  fakeApi(me("office"), {
    "GET /billing/terms": { body: [] },
    "GET /billing/invoices": {
      body: [
        invoice(1, "Nováková", "2026-09-01", "unpaid"),
        invoice(2, "Dvořák", "2026-09-09", "unpaid"),
        invoice(3, "Malý", "2026-09-01", "paid"),
      ],
    },
  });
  renderAt("/office/invoices");
  await screen.findByRole("table");
}

const listed = () => screen.queryAllByRole("link", { name: /^2026-/ }).map((link) => link.textContent!.slice(-1));

describe("finding 17: invoices", () => {
  it("finding 17: searches the number, the family with or without diacritics and the symbol", async () => {
    await invoices();
    expect(screen.getByText("Zobrazeno 3 z 3")).toBeTruthy();
    const search = screen.getByRole("searchbox");
    for (const [text, found] of [
      ["novakova", ["1"]],
      ["NOVÁK", ["1"]],
      ["dvorak", ["2"]],
      ["6-0003", ["3"]],
      ["20260002", ["2"]],
      ["  malý ", ["3"]],
    ] as [string, string[]][]) {
      await userEvent.clear(search);
      await userEvent.type(search, text);
      expect(listed(), text).toEqual(found);
      expect(screen.getByText("Zobrazeno 1 z 3")).toBeTruthy();
    }
    await userEvent.clear(search);
    await userEvent.type(search, "xyz");
    expect(screen.getByText("Žádná faktura neodpovídá.")).toBeTruthy();
    expect(screen.getByText("Zobrazeno 0 z 3")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("finding 17: filters by status, together with the search", async () => {
    await invoices();
    const status = screen.getByLabelText("Stav");
    await userEvent.selectOptions(status, "neuhrazené");
    expect(listed()).toEqual(["1", "2"]);
    // Due today is not overdue yet.
    await userEvent.selectOptions(status, "po splatnosti");
    expect(listed()).toEqual(["1"]);
    await userEvent.selectOptions(status, "uhrazené");
    expect(listed()).toEqual(["3"]);
    await userEvent.type(screen.getByRole("searchbox"), "nov");
    expect(listed()).toEqual([]);
    await userEvent.selectOptions(status, "všechny");
    expect(listed()).toEqual(["1"]);
  });
});

describe("finding 17: the pay page", () => {
  it("finding 17: opens the newest closed month and keeps the older ones closed", async () => {
    const row = { teacher_id: "t1", teacher_name: "Petr", individual_minutes: 60, group_minutes: 0, pay: 500 };
    fakeApi(me("office"), {
      "GET /billing/months": {
        body: ["2026-11", "2026-10", "2026-09"].map((month) => ({ month, closed_on: "2026-12-01", rows: [row] })),
      },
    });
    renderAt("/office/pay");
    await screen.findByRole("region", { name: "listopad 2026" });
    const open = ["listopad 2026", "říjen 2026", "září 2026"].map(
      (name) => screen.getByRole("region", { name }).querySelector("details")!.open,
    );
    expect(open).toEqual([true, false, false]);
    const older = screen.getByRole("region", { name: "říjen 2026" });
    await userEvent.click(older.querySelector("summary")!);
    expect(older.querySelector("details")!.open).toBe(true);
  });
});

// --- finding 25: the teacher's term dates --------------------------------------------------

const year = (name: string, first: number) => ({
  id: `y${first}`,
  name,
  terms: [1, 2].map((number) => ({
    id: `t${first}-${number}`,
    number,
    start: number === 1 ? `${first}-09-01` : `${first + 1}-02-01`,
    end: number === 1 ? `${first + 1}-01-31` : `${first + 1}-06-30`,
    teaching_dates: number === 1 ? [`${first}-09-01`, `${first}-09-02`] : [`${first + 1}-02-01`],
    holidays: number === 1 ? [`${first}-09-28`] : [],
  })),
  breaks: [{ id: `b${first}`, name: `Podzimní ${first}`, start: `${first}-10-29`, end: `${first}-10-30` }],
});

async function termDates(years: unknown[]) {
  now("2026-12-03T10:00:00Z");
  fakeApi(me("teacher"), { "GET /school/years": { body: years } });
  renderAt("/teacher");
  await userEvent.click(await screen.findByRole("link", { name: "Školní rok" }));
  expect(path()).toBe("/teacher/year");
}

describe("finding 25: a teacher's term dates", () => {
  it("finding 25: shows the current and coming years, read only", async () => {
    await termDates([year("2025/26", 2025), year("2026/27", 2026), year("2027/28", 2027)]);
    const current = within(await screen.findByRole("region", { name: "2026/27" }));
    expect(screen.getAllByRole("region").map((r) => r.querySelector("h2")!.textContent)).toEqual([
      "2026/27",
      "2027/28",
    ]);
    expect(current.getByText("út 1. 9. 2026 – ne 31. 1. 2027")).toBeTruthy();
    expect(current.getByText(/Podzimní 2026: čt 29\. 10\. 2026 – pá 30\. 10\. 2026/)).toBeTruthy();
    expect(current.getByText(/Státní svátky: po 28\. 9\. 2026/)).toBeTruthy();
    const dates = current.getByText("Vyučovací dny (2)").closest("details")!;
    expect(dates.open).toBe(false);
    expect(within(screen.getByRole("main")).queryByRole("button")).toBeNull();
    expect(screen.getByRole("main").querySelector("input, select, form")).toBeNull();
  });

  it("finding 25: keeps the API's order, by term start, whatever the years are called", async () => {
    await termDates([year("Rok Slavíka", 2026), year("Druhý rok", 2027)]);
    await screen.findByRole("region", { name: "Rok Slavíka" });
    expect(screen.getAllByRole("region").map((r) => r.querySelector("h2")!.textContent)).toEqual([
      "Rok Slavíka",
      "Druhý rok",
    ]);
  });

  it("finding 25: says so when there is no current or coming year", async () => {
    await termDates([year("2025/26", 2025)]);
    expect(await screen.findByText("Zatím není zadán žádný současný ani příští školní rok.")).toBeTruthy();
  });
});

// --- found in the browser (batches A and B) ----------------------------------------------

describe("found in the browser: places and applications", () => {
  const slot = { teacher_id: "t1", teacher_name: "Petr", room_id: "r1", room: "Malá", building: "Hlavní" };
  const course = { id: "c1", name_cs: "Housle 45 min", name_en: "Violin 45 min", minutes: 45 };
  const enrolment = { ...slot, id: "e1", status: "active", course, group_id: null, weekday: 2, start: "17:00", minutes: 45 };
  const student = { id: "s1", name: "Eliška", birth_date: "2017-03-02", photo_consent: false, adult_self: false };
  const family = {
    id: "f1",
    name: "Novákovi",
    parent_name: "Eva",
    email: "eva@x.test",
    phone: "111",
    language: "cs",
    address: "",
    status: "active",
  };
  const application = {
    id: "a1",
    status: "accepted",
    created_at: "2026-08-01T10:00:00Z",
    family,
    student,
    instrument: "violin",
    course: null,
    minutes: 45,
    days: [0],
    times: "",
    experience: "",
    trial: null,
    offer: null,
    enrolment: { ...enrolment, start_date: "2026-09-01" },
  };
  const detail = (from: string | null) => ({
    family,
    students: [student],
    applications: [{ ...application, enrolment: { ...application.enrolment, changing: from !== null } }],
    enrolments: [
      {
        ...enrolment,
        start_date: "2026-09-01",
        student_id: "s1",
        student_name: "Eliška",
        term: { number: 1, start: "2026-09-01", end: "2027-01-31" },
        from,
        previous: from ? { ...slot, weekday: 0, start: "15:00" } : null,
        end_date: null,
      },
    ],
  });
  const text = () => screen.getByRole("main").textContent!;

  it("finding 1: does not call the new time the time since the start, and ends no line with a comma", async () => {
    fakeApi(me("parent"), {
      "GET /school/family": { body: detail("2026-12-14") },
      "GET /school/family/reenrolments": { body: [] },
    });
    renderAt("/family");
    await screen.findByText(/Platí od po 14\. 12\. 2026/);
    expect(text()).not.toMatch(/od út 1\. 9\. 2026/);
    expect(screen.getByText("Housle 45 min: Středa v 17:00 (45 min), Petr, Hlavní, učebna Malá")).toBeTruthy();
  });

  it("finding 1: tells apart the places of this term and of the next one", async () => {
    const [now] = detail(null).enrolments;
    const next = { ...now, id: "e2", term: { number: 2, start: "2027-02-01", end: "2027-06-30" } };
    fakeApi(me("parent"), {
      "GET /school/family": { body: { ...detail(null), enrolments: [now, next] } },
      "GET /school/family/reenrolments": { body: [] },
    });
    renderAt("/family");
    expect(await screen.findByRole("heading", { name: "Eliška: Housle 45 min, 1. pololetí" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Eliška: Housle 45 min, 2. pololetí" })).toBeTruthy();
  });

  it("found in the browser, finding 17: puts no separator where an application says nothing (office family page)", async () => {
    const empty = { ...application, minutes: null, days: [], times: "", experience: "" };
    fakeApi(me("office"), {
      "GET /school/families/f1": { body: { ...detail(null), applications: [empty] } },
    });
    renderAt("/office/families/f1");
    expect(await screen.findByText("focení: ne")).toBeTruthy();
  });

  it("finding 1: says since when the place runs while no change is ahead", async () => {
    fakeApi(me("parent"), {
      "GET /school/family": { body: detail(null) },
      "GET /school/family/reenrolments": { body: [] },
    });
    renderAt("/family");
    await screen.findByText("Pravidelné lekce");
    expect(text()).toMatch(/učebna Malá, od út 1\. 9\. 2026/);
  });

  it("finding 1: the office's list of applications does not give the new time as valid since the start", async () => {
    fakeApi(me("office"), {
      "GET /school/applications": { body: detail("2026-12-14").applications },
    });
    renderAt("/office/applications");
    await userEvent.selectOptions(await screen.findByRole("combobox"), "all");
    await screen.findByRole("region", { name: /^Eliška/ });
    expect(text()).not.toMatch(/od út 1\. 9\. 2026/);
    expect(text()).toContain("Pravidelný čas se mění.");
  });

  it("found in the browser: a change of one place says that one family is told", async () => {
    const ask = vi.fn().mockReturnValue(false);
    vi.stubGlobal("confirm", ask);
    const [place] = detail(null).enrolments;
    fakeApi(me("office"), {
      "GET /school/families/f1": { body: { ...detail(null), enrolments: [place] } },
      "GET /school/teachers": { body: [] },
      "GET /school/buildings": { body: [] },
      "GET /school/courses": { body: [] },
      "GET /school/years": { body: [] },
      "GET /school/groups": { body: [] },
    });
    renderAt("/office/families/f1");
    const form = await screen.findByRole("form", { name: /^Změna: Eliška/, hidden: true });
    fireEvent.submit(form); // the question comes first; the lists are empty here
    expect(ask.mock.calls[0][0]).toContain("Rodina dostane zprávu.");
  });
});

it("found in the browser, finding 2: with nothing waiting, money back says nothing of invoices to come", async () => {
  fakeApi(me("office"), { "GET /billing/credits": { body: [] } });
  renderAt("/office/money-back");
  expect(await screen.findByText("Žádné čekající vratky.")).toBeTruthy();
  expect(screen.queryByText(/ještě nějaká faktura čeká/)).toBeNull();
});
