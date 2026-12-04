import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Building, Course, Prices, Teacher, Year } from "../api/school";
import { error, fakeApi, me, renderAt, type Call } from "./server";

const years: Year[] = [
  {
    id: "y1",
    name: "2026/27",
    terms: [
      {
        id: "t1",
        number: 1,
        start: "2026-09-01",
        end: "2027-01-31",
        teaching_dates: ["2026-09-01", "2026-09-02"],
        holidays: ["2026-09-28"],
      },
      { id: "t2", number: 2, start: "2027-02-01", end: "2027-06-30", teaching_dates: ["2027-02-01"], holidays: [] },
    ],
    breaks: [{ id: "k1", name: "Podzimní", start: "2026-10-29", end: "2026-10-30" }],
  },
];

const buildings: Building[] = [
  {
    id: "b1",
    name: "Hlavní budova",
    hours: [{ weekday: 0, opens: "13:00", closes: "20:00" }],
    rooms: [
      {
        id: "r1",
        building_id: "b1",
        name: "Sál",
        capacity: 20,
        piano: false,
        grand_piano: true,
        drum_kit: false,
        hall: true,
      },
    ],
  },
];

const courses: Course[] = [
  {
    id: "g1",
    kind: "group",
    instrument: null,
    minutes: 45,
    name_cs: "Zpěváčci",
    name_en: "Little Songbirds",
    size_limit: null,
    min_age: 4,
    max_age: 6,
  },
];

const prices: Prices = { individual: { "30": 5400, "45": 7800, "60": null }, groups: { g1: 3200 } };

const teacher: Teacher = {
  id: "id-teacher",
  name: "Petr Dvořák",
  email: "petr@x.test",
  active: true,
  instruments: ["violin"],
  availability: [{ building_id: "b1", weekday: 0, from: "13:00", to: "15:00", outside_hours: false }],
};

const routes = {
  "GET /school/years": { body: years },
  "GET /school/buildings": { body: buildings },
  "GET /school/courses": { body: courses },
  "GET /school/years/y1/prices": { body: prices },
  "GET /school/teachers": { body: [teacher] },
  "GET /school/teachers/me": { body: teacher },
};

const changes = (calls: Call[]) => calls.filter((c) => c.method !== "GET");
const form = async (name: string) => within(await screen.findByRole("form", { name }));

describe("school year screen", () => {
  it("shows the teaching dates of each term and the holidays", async () => {
    fakeApi(me("office"), routes);
    renderAt("/office/year");
    const first = within(await screen.findByRole("list", { name: "Vyučovací dny 1. pololetí" }));
    expect(first.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["út 1. 9. 2026", "st 2. 9. 2026"]);
    expect(screen.getByText("Vyučovací dny (2)")).toBeTruthy();
    expect(screen.getByText(/Státní svátky: po 28\. 9\. 2026/)).toBeTruthy();
  });

  it("enters a year with two terms", async () => {
    const calls = fakeApi(me("office"), {
      ...routes,
      "GET /school/years": { body: [] },
      "POST /school/years": { status: 201, body: years[0] },
    });
    renderAt("/office/year");
    const year = await form("Nový školní rok");
    await userEvent.type(year.getByLabelText("Název roku"), "2026/27");
    const [from1, from2] = year.getAllByLabelText("Od");
    const [to1, to2] = year.getAllByLabelText("Do");
    await userEvent.type(from1, "2026-09-01");
    await userEvent.type(to1, "2027-01-31");
    await userEvent.type(from2, "2027-02-01");
    await userEvent.type(to2, "2027-06-30");
    await userEvent.click(year.getByRole("button", { name: "Vytvořit rok" }));
    await waitFor(() => expect(changes(calls)).toHaveLength(1));
    expect(changes(calls)[0].body).toEqual({
      name: "2026/27",
      terms: [
        { start: "2026-09-01", end: "2027-01-31" },
        { start: "2027-02-01", end: "2027-06-30" },
      ],
    });
  });

  it("adds a break and shows a refusal in words", async () => {
    const calls = fakeApi(me("office"), {
      ...routes,
      "POST /school/years/y1/breaks": error(422, "break_invalid"),
    });
    renderAt("/office/year");
    const added = await form("Nové prázdniny");
    await userEvent.type(added.getByLabelText("Název prázdnin"), "Jarní");
    await userEvent.type(added.getByLabelText("Od"), "2028-03-08");
    await userEvent.type(added.getByLabelText("Do"), "2028-03-12");
    await userEvent.click(added.getByRole("button", { name: "Přidat prázdniny" }));
    expect((await screen.findByRole("alert")).textContent).toContain("uvnitř školního roku");
    expect(changes(calls)[0].body).toEqual({ name: "Jarní", start: "2028-03-08", end: "2028-03-12" });
  });

  it("asks before deleting a break", async () => {
    const calls = fakeApi(me("office"), { ...routes, "DELETE /school/years/y1/breaks/k1": { status: 204 } });
    const confirm = vi.fn(() => false);
    vi.stubGlobal("confirm", confirm);
    renderAt("/office/year");
    const button = await screen.findByRole("button", { name: "Smazat: Podzimní" });
    await userEvent.click(button);
    expect(confirm).toHaveBeenCalledOnce();
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(button);
    await waitFor(() => expect(changes(calls).map((c) => c.path)).toEqual(["/school/years/y1/breaks/k1"]));
  });
});

describe("buildings screen", () => {
  it("saves a building's hours; an empty day is closed", async () => {
    const calls = fakeApi(me("office"), { ...routes, "PUT /school/buildings/b1": { body: buildings[0] } });
    renderAt("/office/buildings");
    const building = await form("Budova Hlavní budova");
    await userEvent.type(building.getByLabelText("Sobota od"), "09:00");
    await userEvent.type(building.getByLabelText("Sobota do"), "13:00");
    await userEvent.click(building.getByRole("button", { name: "Uložit budovu" }));
    expect((await screen.findByRole("status")).textContent).toBe("Uloženo.");
    expect(changes(calls)[0].body).toEqual({
      name: "Hlavní budova",
      hours: [
        { weekday: 0, opens: "13:00", closes: "20:00" },
        { weekday: 5, opens: "09:00", closes: "13:00" },
      ],
    });
  });

  it("changes a room", async () => {
    const calls = fakeApi(me("office"), { ...routes, "PUT /school/rooms/r1": { body: buildings[0].rooms[0] } });
    renderAt("/office/buildings");
    await userEvent.click(await screen.findByRole("button", { name: "Upravit učebnu Sál" }));
    const room = await form("Upravit učebnu Sál");
    await userEvent.clear(room.getByLabelText("Kapacita (osob)"));
    await userEvent.type(room.getByLabelText("Kapacita (osob)"), "25");
    await userEvent.click(room.getByLabelText("bicí souprava"));
    await userEvent.click(room.getByRole("button", { name: "Uložit učebnu" }));
    await waitFor(() => expect(changes(calls)).toHaveLength(1));
    expect(changes(calls)[0].body).toEqual({
      name: "Sál",
      capacity: 25,
      piano: false,
      grand_piano: true,
      drum_kit: true,
      hall: true,
    });
  });

  it("adds a room and says when the name is taken", async () => {
    const calls = fakeApi(me("office"), { ...routes, "POST /school/buildings/b1/rooms": error(409, "name_taken") });
    renderAt("/office/buildings");
    await userEvent.click(await screen.findByRole("button", { name: "Přidat učebnu" }));
    const room = await form("Nová učebna");
    await userEvent.type(room.getByLabelText("Název učebny"), "Sál");
    await userEvent.type(room.getByLabelText("Kapacita (osob)"), "2");
    await userEvent.click(room.getByRole("button", { name: "Uložit učebnu" }));
    expect((await screen.findByRole("alert")).textContent).toContain("název už se používá");
    expect(changes(calls)[0].body.capacity).toBe(2);
  });
});

describe("courses and prices screen", () => {
  it.each(["/director/courses", "/office/courses"])("lets the director save prices at %s", async (path) => {
    const calls = fakeApi(me("director"), { ...routes, "PUT /school/years/y1/prices": { body: prices } });
    renderAt(path);
    const table = await form("Ceny 2026/27");
    await userEvent.type(table.getByLabelText("Individuální výuka 60 min"), "10200");
    await userEvent.clear(table.getByLabelText("Zpěváčci"));
    await userEvent.click(table.getByRole("button", { name: "Uložit ceny" }));
    expect((await screen.findByRole("status")).textContent).toBe("Uloženo.");
    expect(changes(calls)[0].body).toEqual({
      individual: { "30": 5400, "45": 7800, "60": 10200 },
      groups: { g1: null },
    });
  });

  it("asks before copying the previous prices, then shows them", async () => {
    let current = prices;
    const copied: Prices = { individual: { "30": 100, "45": 200, "60": 300 }, groups: { g1: 400 } };
    const calls = fakeApi(me("director"), {
      ...routes,
      "GET /school/years/y1/prices": () => ({ body: current }),
      "POST /school/years/y1/prices/copy": () => ({ body: (current = copied) }),
    });
    const confirm = vi.fn(() => false);
    vi.stubGlobal("confirm", confirm);
    renderAt("/director/courses");
    const button = await screen.findByRole("button", { name: "Převzít ceny z předchozího roku" });
    await userEvent.click(button);
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(button);
    expect((await screen.findByRole("status")).textContent).toBe("Ceny byly převzaty.");
    expect((screen.getByLabelText("Individuální výuka 30 min") as HTMLInputElement).value).toBe("100");
    await userEvent.type(screen.getByLabelText("Individuální výuka 30 min"), "0");
    expect(screen.queryByText("Ceny byly převzaty.")).toBeNull();
  });

  it("says when there is nothing to copy", async () => {
    fakeApi(me("director"), { ...routes, "POST /school/years/y1/prices/copy": error(409, "no_previous_prices") });
    vi.stubGlobal("confirm", () => true);
    renderAt("/director/courses");
    await userEvent.click(await screen.findByRole("button", { name: "Převzít ceny z předchozího roku" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Žádný dřívější školní rok");
  });

  it("shows the office the prices without a way to change them", async () => {
    fakeApi(me("office"), routes);
    renderAt("/office/courses");
    const table = within(await screen.findByRole("table", { name: "Ceny 2026/27" }));
    expect(table.getByText("5 400 Kč")).toBeTruthy();
    expect(table.getByText("nenastaveno")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Uložit ceny" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Převzít ceny z předchozího roku" })).toBeNull();
    expect(screen.queryByLabelText("Individuální výuka 30 min")).toBeNull();
  });

  it("lets the office change a group course", async () => {
    const calls = fakeApi(me("office"), { ...routes, "PUT /school/courses/g1": { body: courses[0] } });
    renderAt("/office/courses");
    await userEvent.click(await screen.findByText(/^Zpěváčci ·/));
    const group = await form("Zpěváčci");
    await userEvent.type(group.getByLabelText("Nejvyšší počet žáků"), "8");
    await userEvent.click(group.getByRole("button", { name: "Uložit kurz" }));
    await waitFor(() => expect(changes(calls)).toHaveLength(1));
    expect(changes(calls)[0].body).toEqual({
      name_cs: "Zpěváčci",
      name_en: "Little Songbirds",
      minutes: 45,
      size_limit: 8,
      min_age: 4,
      max_age: 6,
    });
  });
});

describe("teachers", () => {
  it("lets the office set instruments", async () => {
    const calls = fakeApi(me("office"), { ...routes, "PUT /school/teachers/id-teacher/instruments": { body: teacher } });
    renderAt("/office/teachers");
    await userEvent.click(await screen.findByText("Petr Dvořák"));
    const instruments = await form("Nástroje: Petr Dvořák");
    await userEvent.click(instruments.getByLabelText("klavír"));
    await userEvent.click(instruments.getByRole("button", { name: "Uložit nástroje" }));
    await waitFor(() => expect(changes(calls)).toHaveLength(1));
    expect(changes(calls)[0].body).toEqual({ instruments: ["violin", "piano"] });
  });

  it("lets a teacher enter their own availability", async () => {
    const calls = fakeApi(me("teacher"), {
      ...routes,
      "PUT /school/teachers/id-teacher/availability": { body: teacher },
    });
    renderAt("/teacher/availability");
    const mine = await form("Dostupnost: Petr Dvořák");
    await userEvent.click(mine.getByRole("button", { name: "Přidat čas" }));
    const added = within(mine.getByRole("group", { name: "Čas 2" }));
    await userEvent.type(added.getByLabelText("Od"), "16:00");
    await userEvent.type(added.getByLabelText("Do"), "18:00");
    await userEvent.click(mine.getByRole("button", { name: "Uložit dostupnost" }));
    expect((await screen.findByRole("status")).textContent).toBe("Uloženo.");
    expect(changes(calls)[0].body).toEqual({
      availability: [
        { building_id: "b1", weekday: 0, from: "13:00", to: "15:00" },
        { building_id: "b1", weekday: 0, from: "16:00", to: "18:00" },
      ],
    });
  });

  it("asks before removing a saved time", async () => {
    fakeApi(me("teacher"), routes);
    const confirm = vi.fn(() => false);
    vi.stubGlobal("confirm", confirm);
    renderAt("/teacher/availability");
    const button = await screen.findByRole("button", { name: "Odebrat čas" });
    await userEvent.click(button);
    expect(screen.getByRole("group", { name: "Čas 1" })).toBeTruthy();
    confirm.mockReturnValue(true);
    await userEvent.click(button);
    expect(screen.queryByRole("group", { name: "Čas 1" })).toBeNull();
  });

  it("marks times outside the opening hours and shows the refusal in words", async () => {
    const outside = { ...teacher, availability: [{ ...teacher.availability[0], outside_hours: true }] };
    fakeApi(me("teacher"), {
      ...routes,
      "GET /school/teachers/me": { body: outside },
      "PUT /school/teachers/id-teacher/availability": error(422, "availability_outside_hours"),
    });
    renderAt("/teacher/availability");
    expect(await screen.findByText("mimo otevírací dobu")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Uložit dostupnost" }));
    expect((await screen.findByRole("alert")).textContent).toContain("mimo otevírací dobu budovy");
  });

  it("says when the teacher has no profile yet", async () => {
    fakeApi(me("teacher"), { ...routes, "GET /school/teachers/me": error(404, "teacher_not_found") });
    renderAt("/teacher/availability");
    expect((await screen.findByRole("alert")).textContent).toContain("Profil učitele");
  });
});
