/** The screens for the audit findings; each test names its finding. */
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { error, fakeApi, me, renderAt, type Call } from "./server";

const changes = (calls: Call[]) => calls.filter((c) => c.method !== "GET" && !c.path.endsWith("/preview"));
const form = async (name: string | RegExp) => within(await screen.findByRole("form", { name }));
const card = async (name: string | RegExp) => within(await screen.findByRole("region", { name }));
const confirmed = (answer = true) => {
  const confirm = vi.fn((_question: string) => answer);
  vi.stubGlobal("confirm", confirm);
  return confirm;
};
const press = (area: Awaited<ReturnType<typeof form>>, name: string) =>
  userEvent.click(area.getByRole("button", { name, hidden: true }));

afterEach(() => vi.useRealTimers());

const place = { teacher_id: "t1", teacher_name: "Petr Dvořák", room_id: "r1", room: "Malá", building: "Hlavní" };
const course = { id: "c1", name_cs: "Housle 45 min", name_en: "Violin 45 min", minutes: 45 };
const teachers = [
  { id: "t1", name: "Petr Dvořák", email: "p@x.test", active: true, instruments: ["violin"], availability: [] },
];
const room = { id: "r1", building_id: "b1", name: "Malá", capacity: 3 };
const buildings = [{ id: "b1", name: "Hlavní", hours: [], rooms: [room] }];
const group = {
  ...place,
  id: "g1",
  course,
  term: { id: "tm1", number: 1, year_name: "2026/27", start: "2026-09-01", end: "2027-01-31" },
  weekday: 1,
  start: "16:00",
  minutes: 45,
  size_limit: 8,
  taken: 2,
  free: 6,
  from: null,
};
const setup = {
  "GET /school/teachers": { body: teachers },
  "GET /school/buildings": { body: buildings },
  "GET /school/courses": { body: [] },
  "GET /school/groups": { body: [group] },
};
const enrolment = {
  ...place,
  id: "e1",
  status: "active",
  course,
  group_id: null,
  weekday: 0,
  start: "15:00",
  minutes: 45,
  start_date: "2026-09-07",
  student_id: "s1",
  student_name: "Eliška",
  term: { number: 1, start: "2026-09-01", end: "2027-01-31" },
  from: null,
  previous: null,
  end_date: null,
};
const family = {
  id: "f1",
  name: "Nováková",
  parent_name: "Eva",
  email: "eva@x.test",
  phone: "111",
  language: "cs",
  address: "",
  status: "active",
  left_at: null,
};
const detail = { family, students: [], applications: [], enrolments: [enrolment] };

describe("finding 1: placements", () => {
  it("changes a weekly time from a date and says from when it applies", async () => {
    const calls = fakeApi(me("office"), {
      ...setup,
      "GET /school/families/f1": { body: detail },
      "POST /school/enrolments/e1/change": { body: { from: "2026-10-12" } },
    });
    const confirm = confirmed();
    renderAt("/office/families/f1");
    const change = await form("Změna: Eliška: Housle 45 min");
    const from = change.getByLabelText("Platí od");
    await userEvent.clear(from);
    await userEvent.type(from, "2026-10-06");
    await userEvent.selectOptions(change.getByLabelText("Den"), "2");
    await press(change, "Změnit čas, učitele nebo učebnu");
    expect((await change.findByRole("status", { hidden: true })).textContent).toContain("12. 10. 2026");
    expect(confirm).toHaveBeenCalledOnce();
    expect(changes(calls)[0].body).toEqual({
      from: "2026-10-06",
      teacher_id: "t1",
      room_id: "r1",
      weekday: 2,
      start: "15:00",
    });
  });

  it("ends an enrolment only after asking, and shows a refusal in Czech", async () => {
    const calls = fakeApi(me("office"), {
      ...setup,
      "GET /school/families/f1": { body: detail },
      "POST /school/enrolments/e1/end": error(422, "change_date_invalid"),
    });
    const confirm = confirmed(false);
    renderAt("/office/families/f1");
    const end = await form("Ukončení: Eliška: Housle 45 min");
    await press(end, "Ukončit zařazení");
    expect(confirm.mock.calls[0][0]).toContain("nejde vzít zpět");
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await press(end, "Ukončit zařazení");
    expect((await end.findByRole("alert", { hidden: true })).textContent).toBe(
      "Datum musí být ode dneška do konce pololetí.",
    );
  });

  it("changes a group's time for everyone", async () => {
    const calls = fakeApi(me("office"), {
      ...setup,
      "GET /school/years": { body: [] },
      "POST /school/groups/g1/change": error(409, "group_has_offers"),
    });
    confirmed();
    renderAt("/office/groups");
    const change = await form(/^Změna: /);
    await press(change, "Změnit čas, učitele nebo učebnu");
    expect((await change.findByRole("alert", { hidden: true })).textContent).toContain("otevřenou nabídku");
    expect(changes(calls)[0].path).toBe("/school/groups/g1/change");
  });

  it("shows an English-speaking parent a change and an end that are ahead", async () => {
    const previous = { ...place, weekday: 0, start: "15:00" };
    const ahead = { ...enrolment, weekday: 2, from: "2026-10-05", previous, end_date: "2026-12-01" };
    fakeApi(me("parent", "en"), {
      "GET /school/family": { body: { ...detail, family: { ...family, language: "en" }, enrolments: [ahead] } },
    });
    renderAt("/family");
    const mine = await card("Eliška, Weekly lessons");
    expect(mine.getByText(/Applies from Mon.*Until then: Monday 15:00/)).toBeTruthy();
    expect(mine.getByText(/Ending: no lessons from/)).toBeTruthy();
    expect(mine.queryByRole("button")).toBeNull();
  });
});

const lesson = {
  id: "l1",
  date: "2026-09-07",
  start: "15:00",
  minutes: 45,
  kind: "individual",
  origin: "regular",
  status: "scheduled",
  cancelled_by: null,
  course,
  ...place,
  building_id: "b1",
  started: false,
  locked: false,
  teacher_active: true,
  excuse_in_time: true,
  students: [
    { student_id: "s1", name: "Eliška", phone: "111", email: "eva@x.test", mark: null, note: "", marked_by: null },
  ],
};
const trial = {
  ...place,
  id: "tr1",
  date: "2026-09-07",
  start: "13:00",
  minutes: 30,
  building_id: "b1",
  course_name: "Housle",
  student: { student_id: "s9", name: "Adam", phone: "222", email: "adam@x.test" },
  started: false,
};
const week = "from=2026-09-07&to=2026-09-13";
const nothing = { inactive_teacher: [], clashes: [] };

async function timetable(role: "office" | "teacher", shown: object, routes = {}) {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-09-09T10:00:00Z") });
  const calls = fakeApi(me(role), {
    ...setup,
    [`GET /school/lessons?${week}`]: { body: [shown] },
    [`GET /school/trials?${week}`]: { body: [trial] },
    "GET /school/attention": { body: nothing },
    ...routes,
  });
  renderAt(`/${role}/timetable`);
  await screen.findByRole("region", { name: /zkušební lekce, Adam/ });
  vi.useRealTimers();
  return calls;
}

describe("the staff timetable", () => {
  it("finding 3: shows trials among the lessons, by time", async () => {
    await timetable("teacher", lesson);
    const names = screen.getAllByRole("region").map((region) => region.getAttribute("aria-label"));
    expect(names[0]).toContain("Adam");
    expect(names[1]).toContain("Eliška");
  });

  it("finding 3: marks a trial pupil in the pupil list", async () => {
    const pupil = { student_id: "s9", name: "Adam", phone: "222", email: "a@x.test", notes: [], trial: true };
    fakeApi(me("teacher"), { "GET /school/teaching/students": { body: [pupil] } });
    renderAt("/teacher/students");
    expect((await card(/Adam/)).getByText("zkušební lekce")).toBeTruthy();
  });

  it("findings 1 and 4: flags inactive teachers and clashing dates for the office", async () => {
    const item = { id: "x", date: "2026-09-14", start: "15:00", course_name: "Housle", teacher_name: "Petr" };
    await timetable(
      "office",
      { ...lesson, teacher_active: false },
      {
        "GET /school/attention": {
          body: {
            inactive_teacher: [{ ...item, kind: "lesson", room: "Malá", students: ["Eliška"] }],
            clashes: [{ ...item, id: "y", code: "teacher_busy", student_name: "Jan", family_id: "f2" }],
          },
        },
      },
    );
    expect((await card("Termíny neaktivních učitelů")).getByText(/Eliška/)).toBeTruthy();
    expect((await card("Termíny v kolizi")).getByText(/učitel je obsazený/)).toBeTruthy();
    expect(screen.getByText("Učitel už není aktivní.")).toBeTruthy();
  });

  it("finding 6: gives a teacher no mark form for a lesson the school cancelled", async () => {
    const cancelled = { ...lesson, status: "cancelled", cancelled_by: "school", started: true };
    await timetable("teacher", cancelled);
    const shown = await card(/Eliška/);
    expect(shown.queryByLabelText("Docházka")).toBeNull();
    expect(shown.getByText("Lekci zrušenou školou může obnovit jen kancelář.")).toBeTruthy();
  });

  it("finding 27: lets the office excuse a pupil for a parent who phones", async () => {
    const calls = await timetable("office", lesson, { "POST /school/lessons/l1/excuse": { body: lesson } });
    const confirm = confirmed();
    await press(await card(/Eliška/), "Omluvit (volal rodič)");
    await waitFor(() => expect(changes(calls)).toHaveLength(1));
    expect(confirm.mock.calls[0][0]).toContain("bude omluvená");
    expect(changes(calls)[0].body).toEqual({ student_id: "s1" });
  });
});

describe("other screens", () => {
  it("finding 19: warns before it cancels started lessons and counts the skipped ones", async () => {
    const calls = fakeApi(me("office"), {
      ...setup,
      "POST /school/cancellations": { body: { cancelled: 1, withdrawn: 0, trials: 2, started_skipped: 3 } },
    });
    const confirm = confirmed();
    renderAt("/office/cancellations");
    const bulk = await form("Zrušit lekce za více dní");
    await bulk.findByRole("option", { name: "Petr Dvořák" });
    await userEvent.selectOptions(bulk.getByLabelText("Učitel"), "t1");
    await userEvent.type(bulk.getByLabelText("Od"), "2026-09-07");
    await userEvent.type(bulk.getByLabelText("Do"), "2026-09-07");
    await press(bulk, "Zrušit lekce");
    const result = (await bulk.findByRole("status")).textContent;
    expect(result).toContain("zkušebních lekcí: 2");
    expect(result).toContain("Přeskočené už začaté lekce: 3.");
    await userEvent.click(bulk.getByLabelText("Zrušit i lekce, které už začaly a nejsou označené"));
    await press(bulk, "Zrušit lekce");
    await waitFor(() => expect(changes(calls)).toHaveLength(2));
    expect(confirm.mock.calls[1][0]).toContain("i když možná proběhly");
    expect(changes(calls)[1].body.include_started).toBe(true);
  });

  it("finding 10: writes to the families after asking", async () => {
    const year = { id: "y1", name: "2026/27", terms: [{ id: "tm2", number: 2 }], breaks: [] };
    const calls = fakeApi(me("office"), {
      "GET /school/years": { body: [year] },
      "GET /school/reenrolments/tm2": {
        body: { term_id: "tm2", deadline: "2027-01-15", notified_at: null, rows: [] },
      },
      "POST /school/reenrolments/tm2/notify": { body: { families: 5 } },
    });
    confirmed();
    renderAt("/office/reenrolment");
    await screen.findByRole("option", { name: /2026\/27/ });
    await userEvent.selectOptions(screen.getByLabelText("Pololetí, na které se potvrzuje"), "tm2");
    await userEvent.click(await screen.findByRole("button", { name: "Napsat rodinám" }));
    expect((await screen.findByRole("status")).textContent).toBe("Odesláno rodinám: 5.");
    expect(changes(calls)).toHaveLength(1);
  });

  it("findings 9 and 26: lists what blocks an edit", async () => {
    const blocking = {
      kind: "lesson",
      date: "2026-09-07",
      start: "15:00",
      teacher: "Bubeník",
      room: "Bicí",
      course: "Bicí 45 min",
    };
    fakeApi(me("office"), {
      ...setup,
      "GET /school/buildings": { body: buildings },
      "PUT /school/rooms/r1": error(409, "change_blocked", { lessons: [blocking], total: 21 }),
    });
    renderAt("/office/buildings");
    await userEvent.click(await screen.findByRole("button", { name: "Upravit učebnu Malá" }));
    await userEvent.click(screen.getByRole("button", { name: "Uložit učebnu" }));
    const refusal = (await screen.findByRole("alert", { hidden: true })).textContent;
    expect(refusal).toContain("celkem 21");
    expect(refusal).toContain("Bubeník");
    expect(refusal).toContain("A další: 20.");
  });

  it("finding 13: edits a concert's program after showing what it would cancel", async () => {
    const entry = { student_name: "Eliška", student_id: "s1", piece: "Menuet", teacher_name: "Petr", teacher_id: "t1" };
    const concert = {
      id: "co1",
      date: "2026-12-14",
      start: "18:00",
      minutes: 120,
      room: "Sál",
      building: "Hlavní",
      title: "Zimní koncert",
      status: "planned",
      started: false,
      items: [entry],
      cancelled_lessons: [],
    };
    const options = {
      halls: [{ id: "hall", name: "Sál", building: "Hlavní" }],
      teachers: [{ id: "t1", name: "Petr Dvořák" }],
      students: [{ id: "s1", name: "Eliška", family_name: "N", photo_consent: false, teacher_ids: ["t1"] }],
    };
    const calls = fakeApi(me("office"), {
      "GET /school/concerts/options": { body: options },
      "GET /school/concerts": { body: [concert] },
      "POST /school/concerts/co1/preview": { body: { lessons: [], makeup_times: [] } },
      "PUT /school/concerts/co1": { body: concert },
    });
    confirmed();
    renderAt("/office/concerts");
    const edit = await form("Úprava: Zimní koncert");
    const piece = edit.getByLabelText("Skladba");
    await userEvent.clear(piece);
    await userEvent.type(piece, "Gavota");
    await press(edit, "Zkontrolovat termín");
    await userEvent.click(await edit.findByRole("button", { name: "Uložit program", hidden: true }));
    await waitFor(() => expect(changes(calls)).toHaveLength(1));
    expect(changes(calls)[0].body).toEqual({
      title: "Zimní koncert",
      items: [{ student_id: "s1", piece: "Gavota", teacher_id: "t1" }],
      cancel_lesson_ids: [],
    });
  });
});

const money = {
  student_name: "Eliška",
  course_name_cs: "Housle 45 min",
  course_name_en: "Violin 45 min",
  lesson_date: "2027-01-12",
  uses: [],
};
const credit = (id: string, family_id: string, family_name: string, remaining: number, next_invoice: boolean) => ({
  ...money,
  id,
  family_id,
  family_name,
  amount: remaining,
  remaining,
  next_invoice,
});

describe("finding 2: money back with no invoice to come", () => {
  it("explains it and lists those families with their sums", async () => {
    fakeApi(me("office"), {
      "GET /billing/credits": {
        body: [
          credit("c1", "f1", "Novákovi", 390, false),
          credit("c2", "f1", "Novákovi", 410, false),
          credit("c3", "f2", "Dvořákovi", 300, true),
        ],
      },
    });
    renderAt("/office/money-back");
    const box = await card("Vratky bez další faktury");
    expect(box.getByText(/až po 31. lednu/)).toBeTruthy();
    const rows = box.getAllByRole("listitem").map((row) => row.textContent!.replace(/\s/g, " "));
    expect(rows).toEqual(["Novákovi: 800 Kč"]);
  });
});

describe("finding 15: after a restore", () => {
  const routes = {
    "GET /billing/bank/rows": { body: [] },
    "GET /billing/invoices": { body: [] },
    "GET /billing/unpaid": { body: [] },
  };

  it.each(["/office/bank", "/office/unpaid"])("says reminders are held and asks before lifting (%s)", async (path) => {
    let since: string | null = "2026-10-05T08:00:00Z";
    const calls = fakeApi(me("office"), {
      ...routes,
      "GET /billing/hold": () => ({ body: { since } }),
      "POST /billing/hold/clear": () => {
        since = null;
        return { body: { since } };
      },
    });
    const confirm = confirmed(false);
    renderAt(path);
    const banner = await card("Upomínky a blokace jsou pozastavené");
    await userEvent.click(banner.getByRole("button", { name: "Znovu zapnout upomínky a blokace" }));
    expect(confirm).toHaveBeenCalledOnce();
    expect(changes(calls)).toEqual([]);
    confirmed(true);
    await userEvent.click(banner.getByRole("button", { name: "Znovu zapnout upomínky a blokace" }));
    await waitFor(() =>
      expect(screen.queryByRole("region", { name: "Upomínky a blokace jsou pozastavené" })).toBeNull(),
    );
    expect(changes(calls).map((c) => c.path)).toEqual(["/billing/hold/clear"]);
  });
});

const rental = {
  id: "r1",
  instrument_id: "n1",
  instrument_cs: "Housle 3/4, č. V-01",
  instrument_en: "Violin 3/4, no. V-01",
  family_id: "f1",
  family_name: "Novákovi",
  student_name: "Eliška",
  term_name_cs: "2026/27, 1. pololetí",
  term_name_en: "2026/27, term 1",
  rented_on: "2026-09-01",
  returned_on: null,
  returned_good: null,
  return_note: null,
  deposit: "not_billed",
  deposit_repaid_on: null,
  deposit_repaid_note: null,
  deletable: true,
};

describe("finding 11: a rental recorded by mistake", () => {
  const routes = { "GET /billing/instruments": { body: [] }, "GET /billing/rentable": { body: [] } };
  const name = "Housle 3/4, č. V-01: Eliška";

  it("is deleted after a question", async () => {
    const calls = fakeApi(me("office"), {
      ...routes,
      "GET /billing/rentals": { body: [rental] },
      "DELETE /billing/rentals/r1": { status: 204 },
    });
    const confirm = confirmed(true);
    renderAt("/office/instruments");
    await userEvent.click((await card(name)).getByRole("button", { name: /Smazat/ }));
    expect(confirm).toHaveBeenCalledOnce();
    await waitFor(() => expect(changes(calls).map((c) => c.method)).toEqual(["DELETE"]));
  });

  it("cannot be deleted once on an invoice", async () => {
    fakeApi(me("office"), { ...routes, "GET /billing/rentals": { body: [{ ...rental, deletable: false }] } });
    renderAt("/office/instruments");
    expect((await card(name)).queryByRole("button", { name: /Smazat/ })).toBeNull();
  });
});

const bill = {
  id: "i1",
  number: "2026-0001",
  family_id: "f1",
  family_name: "Novákovi",
  term_name_cs: "2026/27, 1. pololetí",
  term_name_en: "2026/27, term 1",
  issued_on: "2026-08-18",
  due_on: "2099-09-01",
  total: 7800,
  variable_symbol: "20260001",
  paid: "0.00",
  outstanding: "7800.00",
  state: "unpaid",
  parent_name: "Eva",
  address: "Brno",
  language: "cs",
  account_name: "Songthrush",
  account_number: "1000000001/0100",
  school_address: "Školní 1, Brno",
  school_company_id: "12345678",
  card: false,
  lines: [],
};

describe("findings 7, S1 and S4: the invoice", () => {
  const open = async (shown: object) => {
    fakeApi(me("parent", "cs"), { "GET /billing/family/invoices/i1": { body: shown } });
    renderAt("/family/invoices/i1");
    return await screen.findByRole("article", { name: "Faktura 2026-0001" });
  };

  it("offers no card payment where there is none and names the school", async () => {
    const document = await open(bill);
    expect(screen.queryByRole("button", { name: /Zaplatit/ })).toBeNull();
    expect(document.textContent).toContain("Školní 1, Brno");
    expect(document.textContent).toContain("IČO: 12345678");
    expect(document.textContent).toContain("Platební údaje");
  });

  it("says nothing about how to pay when there is nothing to pay", async () => {
    const document = await open({ ...bill, total: 0, outstanding: "0.00", state: "paid" });
    expect(document.textContent).not.toContain("Platební údaje");
    expect(document.textContent).not.toContain("1000000001/0100");
  });
});

describe("finding 28: an email to one instrument", () => {
  it("offers the instruments by their Czech names and sends the code", async () => {
    const calls = fakeApi(me("office"), {
      "GET /messages/bulk/targets": { body: { teachers: [], courses: [], instruments: ["violin"] } },
      "POST /messages/bulk/preview": { body: { recipients: 2, english: 0, opted_out: 0 } },
    });
    renderAt("/office/messages");
    const bulk = await form("Hromadný e-mail");
    await userEvent.selectOptions(bulk.getByLabelText("Komu"), "instrument");
    await bulk.findByRole("option", { name: "housle" });
    await userEvent.selectOptions(bulk.getByLabelText("Nástroj"), "violin");
    await waitFor(() =>
      expect(calls.filter((c) => c.path === "/messages/bulk/preview").at(-1)?.body).toEqual({
        to: "instrument",
        target_id: null,
        instrument: "violin",
      }),
    );
  });
});

describe("finding 29: staff change their own password", () => {
  const fill = async () => {
    const own = await form("Změna hesla");
    await userEvent.type(own.getByLabelText("Současné heslo"), "old password 1");
    await userEvent.type(own.getByLabelText("Nové heslo"), "new password 12");
    await userEvent.click(own.getByRole("button", { name: "Změnit heslo" }));
    return own;
  };

  it.each(["office", "teacher", "director"] as const)("is linked and works for the %s", async (role) => {
    const calls = fakeApi(me(role), { "POST /identity/me/password": { status: 204 } });
    renderAt(`/${role}/password`);
    const own = await fill();
    expect((await own.findByRole("status")).textContent).toBe("Heslo je změněné.");
    expect(screen.getByRole("link", { name: "Změna hesla" }).getAttribute("href")).toBe(`/${role}/password`);
    expect(changes(calls)[0].body).toEqual({ current: "old password 1", password: "new password 12" });
  });

  it("says that the current password is wrong", async () => {
    fakeApi(me("office"), { "POST /identity/me/password": error(401, "invalid_credentials") });
    renderAt("/office/password");
    const own = await fill();
    expect((await own.findByRole("alert")).textContent).toBe("Současné heslo není správné.");
  });
});

describe("finding 18: notices a parent may switch off", () => {
  it("offers the trial invitation and the moved lesson", async () => {
    const email = {
      trial_invitation: true,
      place_offer: true,
      lesson_cancellation: true,
      lesson_moved: true,
      makeup_booking: true,
      announcement: true,
    };
    const calls = fakeApi(me("parent", "cs"), {
      "GET /messages/family/preferences": { body: { email, sms: { lesson_cancellation: true } } },
      "PUT /messages/family/preferences": { body: { email, sms: { lesson_cancellation: true } } },
    });
    renderAt("/family/messages");
    const choices = await form("Které zprávy chcete dostávat");
    await userEvent.click(choices.getByLabelText("Pozvánka na zkušební lekci"));
    await userEvent.click(choices.getByLabelText("Přesunutá lekce"));
    await userEvent.click(choices.getByRole("button", { name: "Uložit" }));
    await waitFor(() =>
      expect(changes(calls)[0]?.body.email).toEqual({ ...email, trial_invitation: false, lesson_moved: false }),
    );
  });
});
