import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { error, fakeApi, me, renderAt, type Call } from "./server";

const changes = (calls: Call[]) => calls.filter((c) => c.method !== "GET" && !c.path.endsWith("/preview"));
const form = async (name: string | RegExp) => within(await screen.findByRole("form", { name }));
const confirmed = (answer = true) => {
  const confirm = vi.fn((_question: string) => answer);
  vi.stubGlobal("confirm", confirm);
  return confirm;
};

const options = {
  halls: [{ id: "hall", name: "Sál", building: "Hlavní budova" }],
  teachers: [{ id: "t1", name: "Petr Dvořák" }],
  students: [{ id: "s1", name: "Eliška", family_name: "Nováková", photo_consent: false, teacher_ids: ["t1"] }],
};
const lesson = {
  id: "l1",
  date: "2026-12-14",
  start: "18:00",
  course: { name_cs: "Housle 45 min" },
  teacher_name: "Petr Dvořák",
  room: "Malá",
  students: ["Adam"],
};
const concert = {
  id: "c1",
  date: "2026-12-14",
  start: "18:00",
  minutes: 120,
  room: "Sál",
  building: "Hlavní budova",
  title: "Zimní koncert",
  status: "planned",
  started: false,
  items: [{ student_name: "Eliška", piece: "Menuet", teacher_name: "Petr Dvořák", photo_consent: false }],
  cancelled_lessons: [lesson],
};
const routes = {
  "GET /school/concerts/options": { body: options },
  "GET /school/concerts": { body: [] },
  "POST /school/concerts/preview": { body: { lessons: [lesson], makeup_times: [] } },
};

async function write(plan: Awaited<ReturnType<typeof form>>) {
  await userEvent.type(plan.getByLabelText("Název"), "Zimní koncert");
  await userEvent.type(plan.getByLabelText("Datum"), "2026-12-14");
  await userEvent.selectOptions(plan.getByLabelText("Žák"), "s1");
  await userEvent.type(plan.getByLabelText("Skladba"), "Menuet");
}

describe("the office's concerts", () => {
  it("shows what would be cancelled and asks before it plans", async () => {
    const calls = fakeApi(me("office"), { ...routes, "POST /school/concerts": { status: 201, body: concert } });
    const confirm = confirmed(false);
    renderAt("/office/concerts");
    const plan = await form("Nový koncert");
    await write(plan);
    // The pupil's own teacher is filled in.
    expect((plan.getByLabelText("Učitel") as HTMLSelectElement).value).toBe("t1");
    expect(plan.queryByRole("button", { name: "Naplánovat koncert" })).toBeNull();
    await userEvent.click(plan.getByRole("button", { name: "Zkontrolovat termín" }));
    expect(await plan.findByText(/Adam/)).toBeTruthy();

    await userEvent.click(plan.getByRole("button", { name: "Naplánovat koncert" }));
    await waitFor(() => expect(confirm).toHaveBeenCalledOnce());
    expect(confirm.mock.calls[0][0]).toContain("zruší škola: 1");
    expect(changes(calls)).toEqual([]);

    confirm.mockReturnValue(true);
    await userEvent.click(plan.getByRole("button", { name: "Naplánovat koncert" }));
    expect((await plan.findByRole("status")).textContent).toContain("naplánovaný");
    expect(changes(calls)[0].body).toEqual({
      title: "Zimní koncert",
      date: "2026-12-14",
      start: "18:00",
      minutes: 120,
      room_id: "hall",
      items: [{ student_id: "s1", piece: "Menuet", teacher_id: "t1" }],
      cancel_lesson_ids: ["l1"],
    });
  });

  it("asks for a new check when the lessons have changed", async () => {
    fakeApi(me("office"), { ...routes, "POST /school/concerts": error(409, "concert_changed") });
    confirmed();
    renderAt("/office/concerts");
    const plan = await form("Nový koncert");
    await write(plan);
    await userEvent.click(plan.getByRole("button", { name: "Zkontrolovat termín" }));
    await userEvent.click(await plan.findByRole("button", { name: "Naplánovat koncert" }));
    expect((await plan.findByRole("alert")).textContent).toContain("mezitím změnily");
    expect(plan.queryByRole("button", { name: "Naplánovat koncert" })).toBeNull();
  });

  it("asks before it cancels a concert and says that lessons stay cancelled", async () => {
    const calls = fakeApi(me("office"), {
      ...routes,
      "GET /school/concerts": { body: [concert] },
      "POST /school/concerts/c1/cancel": { body: { ...concert, status: "cancelled" } },
    });
    const confirm = confirmed(false);
    renderAt("/office/concerts");
    expect(await screen.findByText(/focení: ne/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Zrušit koncert" }));
    expect(confirm.mock.calls[0][0]).toContain("zůstanou zrušené");
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(screen.getByRole("button", { name: "Zrušit koncert" }));
    expect((await screen.findByRole("status")).textContent).toContain("zůstávají zrušené (počet: 1)");
  });
});

describe("the program", () => {
  const shown = {
    ...concert,
    items: [
      { student_name: "Eliška", piece: "Menuet", teacher_name: "Petr Dvořák", own: true },
      { student_name: "Adam", piece: "Valčík", teacher_name: "Petr Dvořák", own: false },
    ],
  };

  it("is shown to a parent in the family's language", async () => {
    fakeApi(me("parent", "en"), { "GET /school/family/concerts": { body: [{ ...shown, status: "cancelled" }] } });
    renderAt("/family/concerts");
    expect(await screen.findByText("The concert is cancelled.")).toBeTruthy();
    expect(screen.getByText(/Valčík/)).toBeTruthy();
    expect(screen.queryByText(/photos/)).toBeNull();
  });

  it("is shown to a teacher", async () => {
    fakeApi(me("teacher"), { "GET /school/concerts": { body: [shown] } });
    renderAt("/teacher/concerts");
    expect(await screen.findByText(/Menuet/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Zrušit koncert" })).toBeNull();
  });
});

describe("the family's data", () => {
  it("is a plain download link on the family page", async () => {
    fakeApi(me("parent", "en"), {
      "GET /school/family": {
        body: {
          family: { id: "f", name: "N", parent_name: "N", email: "n@x.test", phone: "1", language: "en", address: "" },
          students: [],
          applications: [],
        },
      },
      "GET /school/family/reenrolments": { body: [] },
    });
    renderAt("/family");
    const link = await screen.findByRole("link", { name: "Download your family's data" });
    expect(link.getAttribute("href")).toBe("/api/school/family/export");
  });
});
