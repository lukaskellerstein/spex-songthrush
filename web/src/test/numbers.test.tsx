import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { error, fakeApi, me, renderAt } from "./server";

const shown = {
  terms: [
    { id: "t1", year: "2026/27", number: 1, start: "2026-09-01", end: "2027-01-31" },
    { id: "t2", year: "2026/27", number: 2, start: "2027-02-01", end: "2027-06-30" },
  ],
  term_id: "t1",
  week: "2026-12-14",
  instruments: [{ instrument: "violin", students: 12, waiting: 3 }],
  groups: [{ course_id: "g1", name_cs: "Zpěváčci", students: 8, waiting: 1 }],
  rooms: [{ room_id: "r1", room: "Sál", building: "Hlavní", booked_minutes: 525, open_minutes: 2100 }],
  teachers: [{ teacher_id: "p", name: "Petr Dvořák", minutes: { "2026-09": 105 } }],
  lessons: [
    {
      course: { id: "c", name_cs: "Housle 45 min" },
      held: 40,
      excused: 5,
      not_excused: 2,
      cancelled: 4,
    },
  ],
};
const owed = {
  owed: "7800.50",
  invoices: [{ id: "i1", number: "2026-0001", family_name: "Nováková", due_on: "2026-09-01", outstanding: "7800.50" }],
};
// The page asks for today's week.
const week = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Prague" }).format(new Date());
const routes = {
  [`GET /school/numbers?week=${week}`]: { body: shown },
  [`GET /school/numbers?term_id=t2&week=${week}`]: { body: { ...shown, term_id: "t2", teachers: [] } },
  "GET /billing/numbers/unpaid": { body: owed },
};
const cells = (region: HTMLElement, name: string) =>
  within(within(region).getByRole("row", { name: new RegExp(name) }))
    .getAllByRole("cell")
    .map((cell) => cell.textContent);

describe("the numbers", () => {
  it.each([
    ["director", "/director/numbers"],
    ["office", "/office/numbers"],
  ] as const)("show the %s everything the story names", async (role, path) => {
    const calls = fakeApi(me(role), routes);
    renderAt(path);
    const students = await screen.findByRole("region", { name: "Žáci a čekací listina" });
    expect(cells(students, "Housle|housle")).toEqual([expect.any(String), "12", "3"]);
    expect(cells(students, "Zpěváčci")).toEqual(["Zpěváčci", "8", "1"]);
    expect(cells(screen.getByRole("region", { name: /Využití učeben/ }), "Sál")).toEqual([
      "Hlavní, Sál",
      "8,75",
      "35,00",
      "25 %",
    ]);
    expect(cells(screen.getByRole("region", { name: "Odučené hodiny učitelů" }), "Petr")).toEqual([
      "Petr Dvořák",
      "1,75",
      "0,00",
      "0,00",
      "0,00",
      "0,00",
    ]);
    expect(cells(screen.getByRole("region", { name: "Lekce podle kurzů" }), "Housle 45")).toEqual([
      "Housle 45 min",
      "40",
      "5",
      "2",
      "4",
    ]);
    const unpaid = screen.getByRole("region", { name: "Neuhrazené faktury" });
    expect(await within(unpaid).findByRole("link", { name: "2026-0001" })).toBeTruthy();
    expect(unpaid.textContent).toContain("800,50");

    await userEvent.selectOptions(screen.getByLabelText("Pololetí"), "t2");
    await waitFor(() => expect(calls.some((c) => c.path.includes("term_id=t2"))).toBe(true));
  });

  it("keep the school's part when billing is out of reach", async () => {
    fakeApi(me("director"), { ...routes, "GET /billing/numbers/unpaid": error(503, "service_unavailable") });
    renderAt("/director/numbers");
    expect(await screen.findByRole("region", { name: "Lekce podle kurzů" })).toBeTruthy();
    expect((await screen.findByRole("alert")).textContent).toContain("nedostupná");
  });
});
