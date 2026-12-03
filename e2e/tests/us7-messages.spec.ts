// US7: choices, a same-day cancellation by email and text, and an announcement.
import { expect, test } from "@playwright/test";
import { section, signOut, unique, written } from "./helpers";
import { asOffice, asParent, call, isoDay, setClock, smallSchool } from "./school";

test.afterEach(() => setClock("reset"));

test("a parent chooses, the office cancels today and writes to the school", async ({ page }) => {
  await asOffice(page);
  const school = await smallSchool(page);
  const id = unique();
  const email = `news-${id}@e2e.test`;
  const phone = `+420 700 ${Date.now() % 1_000_000}`;
  const family = await call(page, "school/families", { language: "cs", contacts: [{ name: "R", email, phone }] });
  const student = await call(page, "school/students", { family_id: family.id, name: `Žák ${id}`, birth_date: "2017-03-04" });
  // A trial or weekly lesson today would depend on the hour; the lesson is today whatever the time.
  const term = (await call<{ id: string }[]>(page, "school/terms"))[0];
  const weekday = (new Date().getDay() + 6) % 7;
  await call(page, "school/enrolments", {
    student_id: student.id, course_id: school.course.id, term_id: term.id,
    teacher_id: school.teacher.id, room_id: school.rooms[0].id, weekday, start: "19:00",
  });
  await signOut(page);

  await asParent(page, email);
  await page.getByRole("link", { name: "Zprávy, které dostávám" }).click();
  const saved = page.waitForResponse((r) => r.url().endsWith("/my/preferences") && r.request().method() === "PUT");
  await page.getByLabel("Zrušené hodiny e-mailem").uncheck();
  expect((await saved).ok()).toBeTruthy();
  await page.reload();
  await expect(page.getByLabel("Zrušené hodiny e-mailem")).not.toBeChecked();
  await signOut(page);

  await asOffice(page);
  const lessons = await call<{ id: string; day: string; teacher_id: string }[]>(page, `school/lessons?first=${isoDay(0)}&last=${isoDay(60)}`);
  const next = lessons.find((l) => l.teacher_id === school.teacher.id)!;
  // The morning of the lesson, so that the cancellation is on the same day.
  setClock(`${next.day}T09:00`);
  await page.context().clearCookies();
  await asOffice(page);
  await call(page, "school/lessons/cancel", { lesson_ids: [next.id], confirm: true });
  await expect.poll(() => written("sms", phone).length, { timeout: 20_000 }).toBe(1);

  await page.goto("/");
  await page.getByRole("link", { name: "Zprávy", exact: true }).click();
  const form = section(page, "Zpráva rodičům");
  await form.locator('[name="audience"]').selectOption("teacher");
  await form.locator('[name="audience_id"]').selectOption({ label: `Učitel ${school.id}` });
  await form.locator('[name="subject_cs"]').fill("Koncert");
  await form.locator('[name="body_cs"]').fill(`Zveme vás na koncert ${id}`);
  await form.locator('[name="subject_en"]').fill("Concert");
  await form.locator('[name="body_en"]').fill("You are invited");
  await form.getByRole("button", { name: "Zkontrolovat" }).click();
  await form.getByRole("button", { name: "Odeslat" }).click();
  await expect(form.getByRole("status")).toContainText("Odesláno rodinám: 1");
  await expect.poll(() => written("email", email).filter((t) => t.includes(id) && t.includes("Koncert")).length, { timeout: 20_000 }).toBe(1);
  // The cancellation email was turned off.
  expect(written("email", email).filter((t) => t.includes("Zrušená hodina"))).toHaveLength(0);
});
