import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Application, ApplyOptions, Family, FamilyDetail, GroupSlot, Student } from "../api/joining";
import type { Building, Course, Teacher } from "../api/school";
import { error, fakeApi, me, renderAt, type Call } from "./server";

const changes = (calls: Call[]) => calls.filter((c) => c.method !== "GET");
const form = async (name: string) => within(await screen.findByRole("form", { name }));
const card = async (name: string) => within(await screen.findByRole("region", { name }));

const options: ApplyOptions = {
  instruments: ["piano", "violin"],
  courses: [{ id: "g1", name_cs: "Zpěváčci", name_en: "Little Songbirds", minutes: 45, min_age: 4, max_age: 6 }],
};

const family: Family = {
  id: "f1",
  name: "Nováková",
  parent_name: "Eva Nováková",
  email: "eva@x.test",
  phone: "111",
  language: "cs",
  address: "",
  status: "active",
  left_at: null,
};

const student: Student = {
  id: "s1",
  name: "Eliška Nováková",
  birth_date: "2019-03-05",
  adult_self: false,
  photo_consent: false,
};

const place = { teacher_id: "t1", teacher_name: "Petr Dvořák", room_id: "r1", room: "Malá", building: "Hlavní" };
const violin = { id: "c1", name_cs: "Housle 45 min", name_en: "Violin 45 min", minutes: 45 };
const weekly = {
  ...place,
  id: "o1",
  course: violin,
  group_id: null,
  weekday: 0 as const,
  start: "15:00",
  minutes: 45,
  start_date: "2026-09-07",
};

const application: Application = {
  id: "a1",
  status: "new",
  created_at: "2026-08-20T08:00:00Z",
  family,
  student,
  instrument: "violin",
  course: null,
  minutes: 45,
  days: [0],
  times: "po 15 h",
  experience: "",
  trial: null,
  offer: null,
  enrolment: null,
};

const offered: Application = {
  ...application,
  status: "offered",
  offer: { ...weekly, status: "open" },
  trial: { ...place, id: "tr1", date: "2026-09-01", start: "14:00", minutes: 30 },
};

const detail: FamilyDetail = { family, students: [student], applications: [offered] };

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
const courses: Course[] = [
  { ...violin, kind: "individual", instrument: "violin", size_limit: null, min_age: null, max_age: null },
];
const group: GroupSlot = {
  ...place,
  id: "gs1",
  course: options.courses[0],
  term: { id: "tm1", number: 1, year_name: "2026/27", start: "2026-09-01", end: "2027-01-31" },
  weekday: 1,
  start: "16:00",
  minutes: 45,
  size_limit: 2,
  taken: 2,
  free: 0,
};

const office = {
  "GET /school/applications": { body: [application] },
  "GET /school/teachers": { body: teachers },
  "GET /school/buildings": { body: buildings },
  "GET /school/courses": { body: courses },
  "GET /school/groups": { body: [group] },
};

describe("apply page", () => {
  const routes = { "GET /school/apply/options": { body: options } };

  async function fill() {
    const apply = await form("Přihláška do školy");
    await userEvent.type(apply.getByLabelText("Jméno a příjmení rodiče (nebo dospělého žáka)"), "Eva Nováková");
    await userEvent.type(apply.getByLabelText("E-mail"), "eva@x.test");
    await userEvent.type(apply.getByLabelText("Telefon"), "111");
    await userEvent.type(apply.getByLabelText("Jméno a příjmení dítěte"), "Eliška");
    await userEvent.type(apply.getByLabelText("Datum narození"), "2019-03-05");
    await userEvent.selectOptions(apply.getByLabelText("Nástroj nebo skupinový kurz"), "instrument:violin");
    await userEvent.click(apply.getByLabelText("Středa"));
    await userEvent.click(apply.getByLabelText("Pondělí"));
    return apply;
  }

  it("sends a stranger's application for a child and confirms it", async () => {
    const calls = fakeApi(null, { ...routes, "POST /school/apply": { status: 201, body: { status: "received" } } });
    renderAt("/apply");
    const apply = await fill();
    await userEvent.click(apply.getByRole("button", { name: "Odeslat přihlášku" }));
    expect((await screen.findByRole("status")).textContent).toContain("přihlášku jsme přijali");
    expect(screen.getByRole("link", { name: "Požádat o odkaz pro přihlášení" }).getAttribute("href")).toBe("/signin");
    expect(changes(calls)[0].body).toEqual({
      language: "cs",
      parent_name: "Eva Nováková",
      email: "eva@x.test",
      phone: "111",
      address: "",
      for_self: false,
      student_name: "Eliška",
      birth_date: "2019-03-05",
      photo_consent: false,
      instrument: "violin",
      course_id: null,
      minutes: null,
      days: [0, 2],
      times: "",
      experience: "",
    });
    expect(changes(calls)[0].headers["X-Requested-With"]).toBe("songthrush");
  });

  it("works in English, for oneself and a group course", async () => {
    const calls = fakeApi(null, { ...routes, "POST /school/apply": { status: 201, body: {} } });
    renderAt("/apply");
    await userEvent.click(await screen.findByRole("button", { name: "English" }));
    const apply = await form("Apply to the school");
    await userEvent.click(apply.getByLabelText("Myself (18 or older)"));
    expect(apply.queryByLabelText("The child's full name")).toBeNull();
    await userEvent.type(apply.getByLabelText("Full name of the parent (or adult student)"), "John");
    await userEvent.type(apply.getByLabelText("Email"), "j@x.test");
    await userEvent.type(apply.getByLabelText("Phone"), "1");
    await userEvent.type(apply.getByLabelText("Date of birth"), "1970-01-01");
    await userEvent.selectOptions(apply.getByLabelText("Instrument or group course"), "course:g1");
    await userEvent.click(apply.getByRole("button", { name: "Send the application" }));
    expect((await screen.findByRole("status")).textContent).toContain("received your application");
    expect(changes(calls)[0].body).toMatchObject({
      language: "en",
      for_self: true,
      student_name: null,
      instrument: null,
      course_id: "g1",
    });
  });

  it("says when there were too many applications", async () => {
    fakeApi(null, { ...routes, "POST /school/apply": error(429, "too_many_attempts", { minutes: 15 }) });
    renderAt("/apply");
    const apply = await fill();
    await userEvent.click(apply.getByRole("button", { name: "Odeslat přihlášku" }));
    expect((await screen.findByRole("alert")).textContent).toContain("za 15 minut");
  });

  it("is linked from sign-in", async () => {
    fakeApi(null, routes);
    renderAt("/signin");
    await userEvent.click(await screen.findByRole("link", { name: "Nová přihláška do školy" }));
    expect(screen.getByTestId("path").textContent).toBe("/apply");
  });
});

describe("family area", () => {
  const none = { "GET /school/family/reenrolments": { body: [] } };
  const routes = { ...none, "GET /school/family": { body: detail } };

  it("shows the trial and the offer, and accepts", async () => {
    let current = detail;
    const accepted: Application = {
      ...offered,
      status: "accepted",
      offer: { ...weekly, status: "accepted" },
      enrolment: { ...weekly, status: "active" },
    };
    const calls = fakeApi(me("parent", "cs"), {
      ...none,
      "GET /school/family": () => ({ body: current }),
      "POST /school/family/offers/o1/accept": () => {
        current = { ...detail, applications: [accepted] };
        return { body: accepted };
      },
    });
    renderAt("/family");
    const mine = await card("Eliška Nováková: housle");
    expect(mine.getByText("Zkušební lekce zdarma:").parentElement!.textContent).toContain("út 1. 9. 2026 v 14:00");
    expect(mine.getByText("Nabídka:").parentElement!.textContent).toContain("Pondělí v 15:00");
    await userEvent.click(mine.getByRole("button", { name: "Přijmout místo" }));
    await waitFor(() => expect(mine.queryByRole("button", { name: "Přijmout místo" })).toBeNull());
    expect(mine.getByText("Místo:").parentElement!.textContent).toContain("od po 7. 9. 2026");
    expect(changes(calls).map((c) => c.path)).toEqual(["/school/family/offers/o1/accept"]);
  });

  it("asks before declining", async () => {
    const calls = fakeApi(me("parent", "cs"), {
      ...routes,
      "POST /school/family/offers/o1/decline": error(409, "offer_closed"),
    });
    const confirm = vi.fn(() => false);
    vi.stubGlobal("confirm", confirm);
    renderAt("/family");
    const button = await screen.findByRole("button", { name: "Odmítnout místo" });
    await userEvent.click(button);
    expect(confirm).toHaveBeenCalledOnce();
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(button);
    expect((await screen.findByRole("alert")).textContent).toBe("Nabídka už není otevřená.");
  });

  it("edits contacts and a child, in the family's language", async () => {
    const calls = fakeApi(me("parent", "en"), {
      ...none,
      "GET /school/family": { body: { ...detail, family: { ...family, language: "en" } } },
      "PUT /school/family": error(409, "family_email_taken"),
      "PUT /school/family/students/s1": { body: student },
    });
    renderAt("/family");
    const contacts = await form("Contacts");
    await userEvent.clear(contacts.getByLabelText("Phone"));
    await userEvent.type(contacts.getByLabelText("Phone"), "999");
    await userEvent.click(contacts.getByRole("button", { name: "Save" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Another family uses this email.");
    expect(changes(calls)[0].body).toEqual({
      parent_name: "Eva Nováková",
      email: "eva@x.test",
      phone: "999",
      language: "en",
      address: "",
    });
    const child = await form("Eliška Nováková");
    await userEvent.click(child.getByLabelText("I agree to photos of the student at our concerts"));
    await userEvent.click(child.getByRole("button", { name: "Save" }));
    expect((await screen.findByRole("status")).textContent).toBe("Saved.");
    expect(changes(calls)[1].body).toEqual({
      name: "Eliška Nováková",
      birth_date: "2019-03-05",
      photo_consent: true,
    });
  });
});

describe("office applications", () => {
  it("invites to a trial", async () => {
    const calls = fakeApi(me("office"), { ...office, "POST /school/applications/a1/trial": { body: application } });
    renderAt("/office/applications");
    const one = await card("Eliška Nováková: housle");
    await userEvent.click(one.getByRole("button", { name: "Pozvat na zkušební lekci" }));
    const trial = await form("Zkušební lekce: Eliška Nováková");
    await userEvent.type(trial.getByLabelText("Datum"), "2026-09-07");
    await userEvent.type(trial.getByLabelText("Začátek"), "15:00");
    await userEvent.selectOptions(trial.getByLabelText("Učitel"), "t1");
    await userEvent.selectOptions(trial.getByLabelText("Učebna"), "r1");
    await userEvent.click(trial.getByRole("button", { name: "Odeslat pozvánku" }));
    await waitFor(() => expect(changes(calls)).toHaveLength(1));
    expect(changes(calls)[0].body).toEqual({
      date: "2026-09-07",
      start: "15:00",
      minutes: 45,
      teacher_id: "t1",
      room_id: "r1",
    });
  });

  it("offers a weekly time and says why it is refused", async () => {
    const calls = fakeApi(me("office"), { ...office, "POST /school/applications/a1/offer": error(409, "teacher_busy") });
    renderAt("/office/applications");
    await userEvent.click(await screen.findByRole("button", { name: "Nabídnout místo" }));
    const offer = await form("Nabídka místa: Eliška Nováková");
    await userEvent.selectOptions(offer.getByLabelText("Učitel"), "t1");
    await userEvent.selectOptions(offer.getByLabelText("Učebna"), "r1");
    await userEvent.type(offer.getByLabelText("Začátek"), "15:00");
    await userEvent.type(offer.getByLabelText("Začátek od"), "2026-09-07");
    await userEvent.click(offer.getByRole("button", { name: "Odeslat nabídku" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Učitel v tuto dobu učí jinde");
    expect(changes(calls)[0].body).toEqual({
      course_id: "c1",
      teacher_id: "t1",
      room_id: "r1",
      weekday: 0,
      start: "15:00",
      start_date: "2026-09-07",
    });
  });

  it("offers a group slot", async () => {
    const singer = { ...application, instrument: null, course: options.courses[0], minutes: null };
    const calls = fakeApi(me("office"), {
      ...office,
      "GET /school/applications": { body: [singer] },
      "POST /school/applications/a1/offer": error(409, "group_full"),
    });
    renderAt("/office/applications");
    await userEvent.click(await screen.findByRole("button", { name: "Nabídnout místo" }));
    const offer = await form("Nabídka místa: Eliška Nováková");
    await userEvent.selectOptions(offer.getByLabelText("Skupina"), "gs1");
    await userEvent.type(offer.getByLabelText("Začátek od"), "2026-09-08");
    await userEvent.click(offer.getByRole("button", { name: "Odeslat nabídku" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Skupina je plná.");
    expect(changes(calls)[0].body).toEqual({ group_id: "gs1", start_date: "2026-09-08" });
  });

  it("queues at once, and asks before closing or withdrawing", async () => {
    const calls = fakeApi(me("office"), {
      ...office,
      "GET /school/applications": { body: [application, { ...offered, id: "a2", student: { ...student, name: "Jan" } }] },
      "POST /school/applications/a1/queue": { body: application },
      "POST /school/applications/a1/close": { body: application },
      "POST /school/offers/o1/withdraw": { body: application },
    });
    const confirm = vi.fn(() => false);
    vi.stubGlobal("confirm", confirm);
    renderAt("/office/applications");
    const one = await card("Eliška Nováková: housle");
    const two = await card("Jan: housle");
    await userEvent.click(one.getByRole("button", { name: "Uzavřít přihlášku" }));
    await userEvent.click(two.getByRole("button", { name: "Stáhnout nabídku" }));
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(one.getByRole("button", { name: "Na čekací listinu" }));
    await userEvent.click(one.getByRole("button", { name: "Uzavřít přihlášku" }));
    await userEvent.click(two.getByRole("button", { name: "Stáhnout nabídku" }));
    await waitFor(() =>
      expect(changes(calls).map((c) => c.path)).toEqual([
        "/school/applications/a1/queue",
        "/school/applications/a1/close",
        "/school/offers/o1/withdraw",
      ]),
    );
  });
});

describe("waiting lists and groups", () => {
  it("shows the queue in order, the first marked, and the free places", async () => {
    const waiting = { ...application, status: "waiting" as const };
    const second = { ...waiting, id: "a2", student: { ...student, id: "s2", name: "Jan" } };
    fakeApi(me("office"), {
      ...office,
      "GET /school/waiting-lists": {
        body: [
          {
            instrument: "violin",
            course: null,
            groups: [],
            entries: [
              { ...waiting, first: true },
              { ...second, first: false },
            ],
          },
          { instrument: null, course: options.courses[0], groups: [group], entries: [] },
        ],
      },
    });
    renderAt("/office/waiting");
    const list = await card("housle");
    const names = list.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(names).toEqual(["Eliška Nováková: housle první na řadě", "Jan: housle"]);
    expect((await card("Zpěváčci")).getByText(/volná místa: 0/)).toBeTruthy();
  });

  it("creates a group and asks before deleting one", async () => {
    const calls = fakeApi(me("office"), {
      ...office,
      "GET /school/courses": {
        body: [{ ...options.courses[0], kind: "group", instrument: null, size_limit: 2 }],
      },
      "GET /school/years": {
        body: [
          {
            id: "y1",
            name: "2026/27",
            breaks: [],
            terms: [{ id: "tm1", number: 1, start: "2026-09-01", end: "2027-01-31", teaching_dates: [], holidays: [] }],
          },
        ],
      },
      "POST /school/groups": { status: 201, body: group },
      "DELETE /school/groups/gs1": error(409, "group_in_use"),
    });
    const confirm = vi.fn(() => false);
    vi.stubGlobal("confirm", confirm);
    renderAt("/office/groups");
    const added = await form("Nová skupina");
    await userEvent.selectOptions(added.getByLabelText("Kurz"), "g1");
    await userEvent.selectOptions(added.getByLabelText("Pololetí"), "tm1");
    await userEvent.selectOptions(added.getByLabelText("Učitel"), "t1");
    await userEvent.selectOptions(added.getByLabelText("Učebna"), "r1");
    await userEvent.selectOptions(added.getByLabelText("Den"), "1");
    await userEvent.type(added.getByLabelText("Začátek"), "16:00");
    await userEvent.click(added.getByRole("button", { name: "Vytvořit skupinu" }));
    await waitFor(() => expect(changes(calls)).toHaveLength(1));
    expect(changes(calls)[0].body).toEqual({
      course_id: "g1",
      term_id: "tm1",
      teacher_id: "t1",
      room_id: "r1",
      weekday: 1,
      start: "16:00",
    });
    const remove = (await card("Zpěváčci")).getByRole("button", { name: "Smazat" });
    await userEvent.click(remove);
    expect(changes(calls)).toHaveLength(1);
    confirm.mockReturnValue(true);
    await userEvent.click(remove);
    expect((await screen.findByRole("alert")).textContent).toContain("nelze smazat");
  });
});

describe("office families", () => {
  const routes = {
    ...office,
    "GET /school/families": { body: [{ ...family, students: [student.name] }] },
    "GET /school/families?q=nov%C3%A1": { body: [] },
    "GET /school/families/f1": { body: detail },
  };

  it("searches and adds a family by hand", async () => {
    const calls = fakeApi(me("office"), { ...routes, "POST /school/families": { status: 201, body: detail } });
    renderAt("/office/families");
    expect(await screen.findByRole("link", { name: "Nováková" })).toBeTruthy();
    const search = within(screen.getByRole("search"));
    await userEvent.type(search.getByLabelText("Jméno, e-mail, telefon nebo žák"), "nová");
    await userEvent.click(search.getByRole("button", { name: "Hledat" }));
    expect(await screen.findByText("Žádná rodina nenalezena.")).toBeTruthy();
    const added = await form("Nová rodina");
    await userEvent.type(added.getByLabelText("Jméno a příjmení rodiče (nebo dospělého žáka)"), "Eva");
    await userEvent.type(added.getByLabelText("E-mail"), "e@x.test");
    await userEvent.type(added.getByLabelText("Telefon"), "1");
    await userEvent.click(added.getByRole("button", { name: "Přidat rodinu" }));
    await waitFor(() => expect(screen.getByTestId("path").textContent).toBe("/office/families/f1"));
    expect(changes(calls)[0].body).toMatchObject({ name: null, parent_name: "Eva", language: "cs" });
  });

  it("shows a family, adds a child and an application", async () => {
    const calls = fakeApi(me("office"), {
      ...routes,
      "POST /school/families/f1/students": { status: 201, body: student },
      "POST /school/families/f1/applications": { status: 201, body: application },
    });
    renderAt("/office/families/f1");
    expect(await screen.findByRole("heading", { name: "Nováková" })).toBeTruthy();
    expect(await card("Eliška Nováková: housle")).toBeTruthy();
    await userEvent.click(screen.getByText("Přidat dítě", { selector: "summary" }));
    const child = await form("Přidat dítě");
    await userEvent.type(child.getByLabelText("Jméno žáka"), "Jan");
    await userEvent.type(child.getByLabelText("Datum narození"), "2018-01-01");
    await userEvent.click(child.getByRole("button", { name: "Přidat žáka" }));
    await userEvent.click(await screen.findByText("Přidat přihlášku", { selector: "summary" }));
    const added = await form("Přidat přihlášku");
    await userEvent.selectOptions(added.getByLabelText("Žák"), "s1");
    await userEvent.selectOptions(added.getByLabelText("Nástroj nebo skupinový kurz"), "instrument:piano");
    await userEvent.click(added.getByRole("button", { name: "Uložit přihlášku" }));
    await waitFor(() => expect(changes(calls)).toHaveLength(2));
    expect(changes(calls)[0].body).toEqual({
      name: "Jan",
      birth_date: "2018-01-01",
      photo_consent: false,
      adult_self: false,
    });
    expect(changes(calls)[1].body).toMatchObject({ student_id: "s1", instrument: "piano", course_id: null });
  });

  it("asks before marking a family as left, and brings it back", async () => {
    let current = detail;
    const calls = fakeApi(me("office"), {
      ...routes,
      "GET /school/families/f1": () => ({ body: current }),
      "POST /school/families/f1/left": () => {
        current = { ...detail, family: { ...family, status: "left", left_at: "2026-09-02T10:00:00Z" } };
        return { body: current };
      },
      "POST /school/families/f1/return": () => ({ body: (current = detail) }),
    });
    const confirm = vi.fn(() => false);
    vi.stubGlobal("confirm", confirm);
    renderAt("/office/families/f1");
    const leave = await screen.findByRole("button", { name: "Označit jako odešlou" });
    await userEvent.click(leave);
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(leave);
    expect(await screen.findByText("Rodina odešla st 2. 9. 2026.")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Označit jako vrácenou" }));
    expect(await screen.findByText("Rodina je aktivní.")).toBeTruthy();
  });

  it("is closed to teachers", async () => {
    fakeApi(me("teacher"), routes);
    renderAt("/office/families");
    await waitFor(() => expect(screen.getByTestId("path").textContent).toBe("/teacher"));
  });
});
