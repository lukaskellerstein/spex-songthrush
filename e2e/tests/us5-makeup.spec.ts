// US5: a cancelled lesson can be made up at a time the teacher offers.
import { expect, test } from "@playwright/test";
import { PASSWORD, section, signIn, signOut } from "./helpers";
import { asOffice, asParent, call, family, isoDay, monday, smallSchool } from "./school";

test("offer a time, book it, see it in the lessons", async ({ page }) => {
  await asOffice(page);
  const school = await smallSchool(page);
  const parent = await family(page);
  const teacherEmail = `offers-${school.id}@e2e.test`;
  await call(page, "identity/accounts", { email: teacherEmail, name: "T", role: "teacher", teacher_id: school.teacher.id, password: PASSWORD });
  const term = (await call<{ id: string }[]>(page, "school/terms"))[0];
  await call(page, "school/enrolments", {
    student_id: parent.student.id, course_id: school.course.id, term_id: term.id,
    teacher_id: school.teacher.id, room_id: school.rooms[0].id, weekday: 2, start: "13:00",
  });
  const lessons = await call<{ id: string; day: string; teacher_id: string }[]>(page, `school/lessons?first=${isoDay(0)}&last=${isoDay(90)}`);
  const first = lessons.find((l) => l.teacher_id === school.teacher.id)!;
  await call(page, "school/lessons/cancel", { lesson_ids: [first.id], confirm: true });
  await signOut(page);

  // A Thursday three weeks ahead.
  const thursday = new Date(`${monday(3)}T12:00:00`);
  thursday.setDate(thursday.getDate() + 3);
  const day = thursday.toLocaleDateString("sv-SE");
  await signIn(page, teacherEmail, PASSWORD);
  await page.getByRole("link", { name: "Náhradní termíny" }).click();
  const form = section(page, "Nabídnout termín");
  await form.locator('[name="room_id"]').selectOption({ label: `B ${school.id}` });
  await form.locator('[name="day"]').fill(day);
  await form.locator('[name="start"]').fill("17:00");
  await form.locator('[name="minutes"]').selectOption("45");
  await form.getByRole("button", { name: "Uložit" }).click();
  await expect(section(page, "Náhradní termíny").locator("tbody")).toContainText("volný");
  await signOut(page);

  await asParent(page, parent.email);
  await page.getByRole("link", { name: "Náhradní hodiny" }).click();
  await page.getByRole("button", { name: "Rezervovat" }).click();
  await expect(section(page, "Rezervované náhrady")).toContainText(day);
  await expect(section(page, "Co lze nahradit")).toContainText("Teď není co nahrazovat");
});
