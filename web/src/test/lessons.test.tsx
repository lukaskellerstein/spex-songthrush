import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { FamilyLesson, FamilyLessons, Reenrolment, StaffLesson, ToMove } from "../api/lessons";
import type { Building, Teacher } from "../api/school";
import { error, fakeApi, me, renderAt, type Call } from "./server";

const changes = (calls: Call[]) => calls.filter((c) => c.method !== "GET");
const form = async (name: string | RegExp) => within(await screen.findByRole("form", { name }));
const card = async (name: string | RegExp) => within(await screen.findByRole("region", { name }));
const confirmed = (answer = true) => {
  const confirm = vi.fn((_question: string) => answer);
  vi.stubGlobal("confirm", confirm);
  return confirm;
};

const course = { id: "c1", name_cs: "Housle 45 min", name_en: "Violin 45 min", minutes: 45 };
const base = {
  id: "l1",
  date: "2026-09-07",
  start: "15:00",
  minutes: 45,
  kind: "individual" as const,
  origin: "regular" as const,
  status: "scheduled" as const,
  cancelled_by: null,
  course,
  teacher_id: "t1",
  teacher_name: "Petr Dvořák",
  room_id: "r1",
  room: "Malá",
  building_id: "b1",
  building: "Hlavní",
  started: true,
};

const staffLesson: StaffLesson = {
  ...base,
  locked: false,
  students: [
    {
      student_id: "s1",
      name: "Eliška",
      phone: "111",
      email: "eva@x.test",
      mark: null,
      note: "",
      marked_by: null,
    },
  ],
};

const teachers: Teacher[] = [
  { id: "t1", name: "Petr Dvořák", email: "p@x.test", active: true, instruments: ["violin"], availability: [] },
];
const buildings: Building[] = [
  {
    id: "b1",
    name: "Hlavní",
    hours: [],
    rooms: [
      {
        id: "r1",
        building_id: "b1",
        name: "Malá",
        capacity: 3,
        piano: false,
        grand_piano: false,
        drum_kit: false,
        hall: false,
      },
    ],
  },
];
const setup = { "GET /school/teachers": { body: teachers }, "GET /school/buildings": { body: buildings } };

/** The path of the week that the timetable page asks for. */
async function weekPath(calls: Call[]) {
  await waitFor(() => expect(calls.some((c) => c.path.startsWith("/school/lessons?"))).toBe(true));
  return calls.find((c) => c.path.startsWith("/school/lessons?"))!.path;
}

/** Opens the timetable at the week of 7 September 2026, whatever today is. */
async function timetable(role: "teacher" | "office", lesson: StaffLesson, routes = {}) {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-09-09T10:00:00Z") });
  const week = "/school/lessons?from=2026-09-07&to=2026-09-13";
  const calls = fakeApi(me(role), { ...setup, ...routes, [`GET ${week}`]: { body: [lesson] } });
  renderAt(`/${role}/timetable`);
  expect(await weekPath(calls)).toBe(week);
  vi.useRealTimers();
  return calls;
}

describe("timetables", () => {
  it("lets a teacher mark a started lesson with a note", async () => {
    const calls = await timetable("teacher", staffLesson, { "PUT /school/lessons/l1/marks": { body: staffLesson } });
    const lesson = await card(/Eliška/);
    const save = lesson.getByRole("button", { name: "Uložit docházku", hidden: true });
    expect((save as HTMLButtonElement).disabled).toBe(true);
    await userEvent.selectOptions(lesson.getByLabelText("Docházka"), "attended");
    await userEvent.type(lesson.getByLabelText("Poznámka pro rodiče"), "Stupnice");
    await userEvent.click(save);
    await waitFor(() => expect(changes(calls)).toHaveLength(1));
    expect(changes(calls)[0].body).toEqual({ students: [{ student_id: "s1", mark: "attended", note: "Stupnice" }] });
    // A teacher cancels only as the teacher, and has no office filters.
    expect(lesson.queryByRole("button", { name: "Zrušit – škola", hidden: true })).toBeNull();
    expect(screen.queryByLabelText("Budova")).toBeNull();
  });

  it("does not save while a note has no mark", async () => {
    const second = { ...staffLesson.students[0], student_id: "s2", name: "Jan" };
    await timetable("teacher", { ...staffLesson, students: [...staffLesson.students, second] });
    const lesson = await card(/Eliška/);
    const save = () => lesson.getByRole("button", { name: "Uložit docházku", hidden: true }) as HTMLButtonElement;
    const [mark, otherMark] = lesson.getAllByLabelText("Docházka");
    await userEvent.selectOptions(mark, "attended");
    await userEvent.type(lesson.getAllByLabelText("Poznámka pro rodiče")[1], "Etuda");
    expect(save().disabled).toBe(true);
    expect(lesson.getByText("K poznámce vyberte i docházku.")).toBeTruthy();
    await userEvent.selectOptions(otherMark, "excused");
    expect(save().disabled).toBe(false);
    expect(lesson.queryByText("K poznámce vyberte i docházku.")).toBeNull();
  });

  it("asks the office before cancelling, and filters by teacher", async () => {
    const calls = await timetable(
      "office",
      { ...staffLesson, started: false },
      { "POST /school/lessons/l1/cancel": error(409, "month_closed") },
    );
    const lesson = await card(/Eliška/);
    expect(lesson.queryByLabelText("Docházka")).toBeNull();
    const confirm = confirmed(false);
    const cancel = lesson.getByRole("button", { name: "Zrušit – škola", hidden: true });
    await userEvent.click(cancel);
    expect(confirm).toHaveBeenCalledOnce();
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(cancel);
    expect((await lesson.findByRole("alert", { hidden: true })).textContent).toContain("Měsíc je uzavřen");
    expect(changes(calls)[0].body).toEqual({ by: "school", note: null });
    await userEvent.selectOptions(screen.getByLabelText("Učitel"), "t1");
    await waitFor(() => expect(calls.some((c) => c.path.endsWith("&teacher_id=t1"))).toBe(true));
  });
});

describe("office", () => {
  it("cancels a teacher's days in one step", async () => {
    const calls = fakeApi(me("office"), {
      ...setup,
      "POST /school/cancellations": { body: { cancelled: 4, withdrawn: 1, trials: 0, started_skipped: 0 } },
    });
    const confirm = confirmed();
    renderAt("/office/cancellations");
    const bulk = await form("Zrušit lekce za více dní");
    await bulk.findByRole("option", { name: "Petr Dvořák" });
    await userEvent.selectOptions(bulk.getByLabelText("Učitel"), "t1");
    await userEvent.type(bulk.getByLabelText("Od"), "2026-09-07");
    await userEvent.type(bulk.getByLabelText("Do"), "2026-09-08");
    await userEvent.click(bulk.getByRole("button", { name: "Zrušit lekce" }));
    expect((await bulk.findByRole("status")).textContent).toContain("Zrušeno lekcí: 4");
    expect(confirm.mock.calls[0][0]).toContain("Petr Dvořák");
    expect(changes(calls)[0].body).toEqual({
      by: "teacher",
      teacher_id: "t1",
      from: "2026-09-07",
      to: "2026-09-08",
      include_started: false,
    });
  });

  it("moves a waiting group lesson, but not one of a closed month", async () => {
    const waiting: ToMove[] = [
      { ...staffLesson, kind: "group", status: "cancelled", cancelled_by: "school", movable: true },
      { ...staffLesson, id: "l2", date: "2026-08-31", status: "cancelled", locked: true, movable: false },
    ];
    const calls = fakeApi(me("office"), {
      ...setup,
      "GET /school/lessons/to-move": { body: waiting },
      "POST /school/lessons/l1/move": error(409, "room_busy"),
    });
    renderAt("/office/to-move");
    const move = await form("Přesunout lekci");
    expect(screen.getAllByRole("form")).toHaveLength(1);
    expect(screen.getByText(/lekci už nelze přesunout/)).toBeTruthy();
    await userEvent.type(move.getByLabelText("Nové datum"), "2026-09-09");
    await userEvent.click(move.getByRole("button", { name: "Přesunout lekci" }));
    expect((await move.findByRole("alert")).textContent).toBe("Učebna je v tuto dobu obsazená.");
    expect(changes(calls)[0].body).toEqual({ date: "2026-09-09", start: "15:00", room_id: "r1" });
  });
});

const place = { teacher_id: "t1", teacher_name: "Petr Dvořák", room_id: "r1", room: "Malá", building: "Hlavní" };
const pending: Reenrolment = {
  ...place,
  enrolment_id: "e1",
  student_name: "Eliška",
  course,
  term: { id: "tm2", number: 2, year_name: "2026/27", start: "2027-02-01", end: "2027-06-30" },
  deadline: "2027-01-15",
  status: "pending",
  weekday: 0,
  start: "15:00",
  minutes: 45,
};

describe("re-enrolment", () => {
  it("opens a round and shows a place that clashes", async () => {
    const year = {
      id: "y1",
      name: "2026/27",
      breaks: [],
      terms: [{ id: "tm2", number: 2, start: "2027-02-01", end: "2027-06-30", teaching_dates: [], holidays: [] }],
    };
    const rows = [{ ...pending, family_id: "f1", family_name: "Nováková", problem: "teacher_busy" }];
    let round = { term_id: "tm2", deadline: null as string | null, rows: [] as typeof rows };
    const calls = fakeApi(me("office"), {
      "GET /school/years": { body: [year] },
      "GET /school/reenrolments/tm2": () => ({ body: round }),
      "PUT /school/reenrolments/tm2": () => {
        round = { term_id: "tm2", deadline: "2027-01-15", rows };
        return { body: round };
      },
    });
    renderAt("/office/reenrolment");
    await screen.findByRole("option", { name: "2026/27, 2. pololetí" });
    await userEvent.selectOptions(screen.getByLabelText("Pololetí, na které se potvrzuje"), "tm2");
    const open = await form("Otevřít potvrzování");
    await userEvent.type(open.getByLabelText("Potvrdit do (včetně)"), "2027-01-15");
    await userEvent.click(open.getByRole("button", { name: "Otevřít potvrzování" }));
    const row = await card("Eliška: Housle 45 min");
    expect(row.getByRole("alert").textContent).toContain("Učitel v tuto dobu");
    expect(row.getByRole("button", { name: "Potvrdit za rodinu" })).toBeTruthy();
    expect(changes(calls)[0].body).toEqual({ deadline: "2027-01-15" });
  });

  it("lets the parent confirm, and asks before giving the place up", async () => {
    let status: Reenrolment["status"] = "pending";
    const calls = fakeApi(me("parent", "en"), {
      "GET /school/family": { body: { family: { ...place, language: "en" }, students: [], applications: [] } },
      "GET /school/family/reenrolments": () => ({ body: [{ ...pending, status }] }),
      "POST /school/family/reenrolments/e1/confirm": () => {
        status = "confirmed";
        return { body: { ...pending, status } };
      },
    });
    const confirm = confirmed(false);
    renderAt("/family");
    const mine = await card(/Term 2 of 2026\/27: Eliška/);
    await userEvent.click(mine.getByRole("button", { name: "Do not continue" }));
    expect(confirm).toHaveBeenCalledOnce();
    expect(changes(calls)).toEqual([]);
    await userEvent.click(mine.getByRole("button", { name: "Confirm the place" }));
    expect(await mine.findByText("confirmed")).toBeTruthy();
  });
});

const mine: FamilyLesson = {
  ...base,
  date: "2099-09-07",
  started: false,
  student_id: "s1",
  student_name: "Eliška",
  mark: null,
  note: "",
  can_excuse: true,
  excuse_in_time: false,
  can_cancel_booking: false,
};

const family: FamilyLessons = {
  blocked: false,
  lessons: [
    { ...mine, id: "old", date: "2020-09-07", started: true, can_excuse: false, mark: "attended", note: "Stupnice" },
    mine,
  ],
  entitlements: [
    {
      lesson_id: "missed",
      student_id: "s1",
      student_name: "Eliška",
      course,
      date: "2026-09-14",
      start: "15:00",
      reason: "cancelled",
      term_end: "2027-01-31",
      times: [
        {
          makeup_time_id: "m1",
          date: "2099-09-15",
          start: "17:00",
          minutes: 45,
          teacher_name: "Petr Dvořák",
          room: "Malá",
          building: "Hlavní",
        },
      ],
    },
  ],
};

describe("family lessons", () => {
  it("shows notes, warns of a late excuse and books a make-up", async () => {
    const calls = fakeApi(me("parent", "cs"), {
      "GET /school/family/lessons": { body: family },
      "POST /school/family/lessons/l1/excuse": { body: mine },
      "POST /school/family/makeups": error(409, "makeup_time_taken"),
    });
    const confirm = confirmed();
    renderAt("/family/lessons");
    expect(await screen.findByText("Stupnice")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Omluvit" }));
    expect(confirm.mock.calls[0][0]).toContain("neomluvená");
    await waitFor(() => expect(changes(calls)[0].body).toEqual({ student_id: "s1" }));

    const makeup = await form(/Náhrada za/);
    await userEvent.selectOptions(makeup.getByLabelText("Termín"), "m1");
    await userEvent.click(makeup.getByRole("button", { name: "Rezervovat" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Termín už je obsazený.");
    expect(changes(calls)[1].body).toEqual({ lesson_id: "missed", makeup_time_id: "m1" });
  });

  it("still says why when the refused time was the only one", async () => {
    let current = family;
    fakeApi(me("parent", "cs"), {
      "GET /school/family/lessons": () => ({ body: current }),
      "POST /school/family/makeups": () => {
        current = { ...family, entitlements: [{ ...family.entitlements[0], times: [] }] };
        return error(409, "makeup_time_taken");
      },
    });
    renderAt("/family/lessons");
    const makeup = await form(/Náhrada za/);
    await userEvent.selectOptions(makeup.getByLabelText("Termín"), "m1");
    await userEvent.click(makeup.getByRole("button", { name: "Rezervovat" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Termín už je obsazený.");
    await waitFor(() => expect(screen.queryByRole("form", { name: /Náhrada za/ })).toBeNull());
    expect(screen.getByRole("alert").textContent).toBe("Termín už je obsazený.");
  });

  it("cancels a booking in English and tells a blocked family", async () => {
    const booked = { ...mine, origin: "makeup" as const, can_excuse: false, can_cancel_booking: true };
    const calls = fakeApi(me("parent", "en"), {
      "GET /school/family/lessons": { body: { ...family, blocked: true, lessons: [booked] } },
      "POST /school/family/makeups/l1/cancel": error(409, "too_late"),
    });
    confirmed();
    renderAt("/family/lessons");
    expect((await screen.findByRole("alert")).textContent).toContain("cannot be booked");
    expect((screen.getByRole("button", { name: "Book" }) as HTMLButtonElement).disabled).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Cancel the booking" }));
    expect(await screen.findByText("This is possible until 24 hours ahead only.")).toBeTruthy();
    expect(changes(calls).map((c) => c.path)).toEqual(["/school/family/makeups/l1/cancel"]);
  });
});

describe("teacher", () => {
  it("lists students with the parents' contacts and notes", async () => {
    fakeApi(me("teacher"), {
      "GET /school/teaching/students": {
        body: [
          {
            student_id: "s1",
            name: "Eliška",
            phone: "111",
            email: "eva@x.test",
            notes: [{ date: "2026-09-07", note: "Stupnice" }],
          },
        ],
      },
    });
    renderAt("/teacher/students");
    const student = await card("Eliška");
    expect(student.getByRole("link", { name: "111" }).getAttribute("href")).toBe("tel:111");
    expect(student.getByText(/Stupnice/)).toBeTruthy();
  });

  it("offers a make-up time and asks before withdrawing one", async () => {
    const time = { ...place, id: "m1", date: "2099-09-15", start: "17:00", minutes: 45, status: "open" };
    const calls = fakeApi(me("teacher"), {
      ...setup,
      "GET /school/makeup-times": { body: [{ ...time, student_name: null }] },
      "POST /school/makeup-times": error(409, "teacher_busy"),
      "DELETE /school/makeup-times/m1": { status: 204 },
    });
    const confirm = confirmed();
    renderAt("/teacher/times");
    await userEvent.click(await screen.findByRole("button", { name: "Stáhnout termín" }));
    expect(confirm).toHaveBeenCalledOnce();
    const offer = await form("Nabídnout termín");
    await userEvent.type(offer.getByLabelText("Datum"), "2099-09-16");
    await userEvent.type(offer.getByLabelText("Začátek"), "17:00");
    await userEvent.selectOptions(offer.getByLabelText("Učebna"), "r1");
    await userEvent.click(offer.getByRole("button", { name: "Nabídnout" }));
    expect((await offer.findByRole("alert")).textContent).toContain("Učitel v tuto dobu");
    expect(changes(calls)[1].body).toEqual({ date: "2099-09-16", start: "17:00", minutes: 45, room_id: "r1" });
  });
});
