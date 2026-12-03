// US4 at phone width: the parent excuses, the teacher marks, the parent reads the note.
import { expect, test } from "@playwright/test";
import { PASSWORD, signIn, signOut } from "./helpers";
import { asOffice, asParent, call, family, isoDay, setClock, smallSchool } from "./school";

// The clock is put back even when the journey fails, for the journeys that follow.
test.afterEach(() => setClock("reset"));

test("excuse, mark and read the note on a phone", async ({ page }, info) => {
  page.on("dialog", (dialog) => dialog.accept());
  await asOffice(page);
  const school = await smallSchool(page);
  const parent = await family(page);
  const teacherEmail = `marking-${school.id}-${parent.id}@e2e.test`;
  await call(page, "identity/accounts", { email: teacherEmail, name: "T", role: "teacher", teacher_id: school.teacher.id, password: PASSWORD });
  // A trial-sized check needs a lesson ahead: weekly on a weekday three days from today.
  const day = new Date(`${isoDay(3)}T12:00:00`);
  const weekday = (day.getDay() + 6) % 7;
  const start = info.project.name === "phone" ? "11:00" : "09:00";
  const term = (await call<{ id: string }[]>(page, "school/terms"))[0];
  await call(page, "school/enrolments", {
    student_id: parent.student.id, course_id: school.course.id, term_id: term.id,
    teacher_id: school.teacher.id, room_id: school.rooms[0].id, weekday, start,
  });
  const lessons = await call<{ id: string; day: string; teacher_id: string; students: { participant_id: string }[] }[]>(
    page, `school/lessons?first=${isoDay(0)}&last=${isoDay(60)}`,
  );
  const first = lessons.find((l) => l.teacher_id === school.teacher.id)!;
  await signOut(page);

  const used = await asParent(page, parent.email);
  await page.getByRole("link", { name: "Hodiny", exact: true }).click();
  await page.getByLabel("Týden").fill(first.day);
  await page.getByRole("button", { name: `Omluvit: Žák ${parent.id}` }).click();
  await expect(page.locator("tbody")).toContainText("omluven(a)");
  await signOut(page);

  await signIn(page, teacherEmail, PASSWORD);
  await page.getByRole("link", { name: "Hodiny", exact: true }).click();
  await page.getByLabel("Týden").fill(first.day);
  await expect(page.locator("tbody")).toContainText("omluven(a)");
  // The lesson is still ahead, so only the teacher's own cancellation is possible.
  await page.getByRole("button", { name: "Docházka" }).click();
  await expect(page.getByRole("button", { name: "Tuto hodinu nemohu učit" })).toBeVisible();

  // After the lesson. Sessions run out as the clock moves, so everyone signs in again.
  await page.context().clearCookies();
  setClock(`${first.day}T20:00`);
  await page.goto("/");
  await signIn(page, teacherEmail, PASSWORD);
  await page.getByRole("link", { name: "Hodiny", exact: true }).click();
  await page.getByLabel("Týden").fill(first.day);
  await page.getByRole("button", { name: "Docházka" }).click();
  await page.getByLabel("Poznámka pro rodiče").fill("Zahrát stupnici C dur");
  await page.getByRole("button", { name: "Uložit" }).click();
  await expect(page.locator("tbody")).toContainText("Zahrát stupnici C dur");
  await signOut(page);

  await asParent(page, parent.email, used);
  await page.getByRole("link", { name: "Hodiny", exact: true }).click();
  await page.getByLabel("Týden").fill(first.day);
  await expect(page.locator("tbody")).toContainText("Zahrát stupnici C dur");
});
