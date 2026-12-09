// Quickstart rows that no screen journey covers, against the running system: 11 instruments,
// 15 a concert over lessons, 16 an invoice sent while messages is stopped.
import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { DIRECTOR, signIn, signOut, written } from "./helpers";
import { asOffice, call, discountRule, family, isoDay, smallSchool } from "./school";

const compose = (...args: string[]) =>
  execFileSync("docker", ["compose", ...args], { cwd: join(import.meta.dirname, "..", ".."), stdio: "pipe" });

test.afterEach(() => compose("up", "-d", "--wait", "messages"));

test("rent and repair, a concert over a lesson, an invoice while messages is down", async ({ page }) => {
  test.setTimeout(180_000);
  await asOffice(page);
  const school = await smallSchool(page);
  const renting = await family(page);
  const term = (await call<{ id: string; school_year_id: string; number: number }[]>(page, "school/terms"))[0];
  const hall = await call(page, "school/rooms", { building_id: school.building.id, name: `Sál ${school.id}`, capacity: 20, has_piano: true, is_hall: true });
  const day = new Date(`${isoDay(9)}T12:00:00`);
  await call(page, "school/enrolments", {
    student_id: renting.student.id, course_id: school.course.id, term_id: term.id,
    teacher_id: school.teacher.id, room_id: school.rooms[0].id, weekday: (day.getDay() + 6) % 7, start: "17:00",
  });

  // 15: the office sees the clash first, then the lesson is cancelled with a make-up right.
  const concert = await call(page, "school/concerts", {
    day: isoDay(9), start: "16:00", end: "19:00", room_id: hall.id,
    items: [{ student_id: renting.student.id, piece: "Menuet", teacher_id: school.teacher.id }],
  });
  const preview = await call<{ lessons: unknown[] }>(page, `school/concerts/${concert.id}/preview`, undefined, "POST");
  expect(preview.lessons.length).toBe(1);
  await call(page, `school/concerts/${concert.id}/confirm`, { confirm: true });
  const lessons = await call<{ state: string; students: { mark: string }[] }[]>(page, `school/lessons?first=${isoDay(9)}&last=${isoDay(9)}`);
  expect(lessons.map((l) => l.state)).toContain("cancelled_school");

  // 11: rent, return in good condition, repair cannot be rented.
  await expect.poll(async () => (await call<{ id: string }[]>(page, "billing/students")).map((s) => s.id)).toContain(renting.student.id);
  const violin = await call(page, "billing/instruments", { number: `W-${school.id}`, type: "housle" });
  const rental = await call(page, "billing/rentals", { instrument_id: violin.id, student_id: renting.student.id, from_day: isoDay(0) });
  await signOut(page);

  // 16: the invoice is issued while messages is stopped, and written once when it returns.
  await signIn(page, DIRECTOR.email, DIRECTOR.password);
  await call(page, "billing/school-details", { name: "Zkušební škola", address: "Smyšlená 1", company_id: "00000000", bank_account: "000000/0000" }, "PUT");
  await expect.poll(async () => (await call<{ courses: { id: string }[] }>(page, "billing/catalog")).courses.map((c) => c.id)).toContain(school.course.id);
  for (const course of await call<{ id: string }[]>(page, "school/courses")) {
    await call(page, "billing/prices", { school_year_id: term.school_year_id, course_id: course.id, amount: 7800 }, "PUT");
  }
  await discountRule(page, term);
  compose("stop", "messages");
  await expect.poll(async () => {
    const preview = await call<{ invoices: { family_id: string }[] }>(page, "billing/invoice-runs/preview", { term_id: term.id });
    return preview.invoices.map((i) => i.family_id);
  }, { timeout: 30_000 }).toContain(renting.familyId);
  await call(page, "billing/invoice-runs", { term_id: term.id });
  const invoice = (await call<{ family_id: string; number: string; total: number }[]>(page, "billing/invoices")).find((i) => i.family_id === renting.familyId)!;
  expect(invoice.total).toBe(7800 + 900 + 2000);
  expect(written("email", renting.email).filter((t) => t.includes(invoice.number))).toEqual([]);
  compose("up", "-d", "--wait", "messages");
  await expect.poll(() => written("email", renting.email).filter((t) => t.includes(invoice.number)).length, { timeout: 60_000 }).toBe(1);
  await page.waitForTimeout(5_000);
  expect(written("email", renting.email).filter((t) => t.includes(invoice.number)).length).toBe(1);

  await call(page, `billing/rentals/${rental.id}/return`, { returned_on: isoDay(0), condition: "good" });
  const shown = (await call<{ id: string; deposit_to_repay: number }[]>(page, "billing/rentals")).find((r) => r.id === rental.id)!;
  expect(shown.deposit_to_repay).toBe(2000);
  await call(page, `billing/instruments/${violin.id}`, { state: "repair" }, "PATCH");
  const refused = await page.request.post("/api/billing/rentals", { data: { instrument_id: violin.id, student_id: renting.student.id, from_day: isoDay(0) }, headers: { "X-Requested-With": "e2e" } });
  expect(refused.status()).toBe(409);
});
