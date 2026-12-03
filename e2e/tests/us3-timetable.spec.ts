// US3: plan the timetable; a clash is refused with its reason, valid entries give the lessons.
import { expect, test } from "@playwright/test";
import { fill, section } from "./helpers";
import { asOffice, family, smallSchool } from "./school";

test("book a lesson, be refused a clash, cancel a teacher's day", async ({ page }) => {
  await asOffice(page);
  const school = await smallSchool(page);
  const first = await family(page);
  const second = await family(page);
  const id = school.id;
  await page.goto("/timetable");

  const form = section(page, "Nová individuální hodina");
  const when = {
    course_id: `Klavír ${id}`,
    term_id: school.term.first_day,
    teacher_id: `Učitel ${id}`,
    weekday: "pondělí",
    start: "15:00",
  };
  const choose = async (student: string, room: string) => {
    await form.locator('[name="student_id"]').selectOption({ label: `Žák ${student} (Rodič ${student})` });
    await form.locator('[name="course_id"]').selectOption({ label: when.course_id });
    await form.locator('[name="term_id"]').selectOption({ index: 1 });
    await form.locator('[name="teacher_id"]').selectOption({ label: when.teacher_id });
    await form.locator('[name="room_id"]').selectOption({ label: room });
    await form.locator('[name="weekday"]').selectOption({ label: when.weekday });
    await form.locator('[name="start"]').fill(when.start);
    await form.getByRole("button", { name: "Uložit" }).click();
  };
  await choose(first.id, `A ${id}`);
  await expect(section(page, "Zápisy").locator("tbody")).toContainText(`Žák ${first.id}`);
  await choose(second.id, `B ${id}`);
  await expect(form.getByRole("alert")).toContainText("Učitel už v tu dobu učí");

  const start = new Date(`${school.term.first_day}T12:00:00`);
  const monday = start.toLocaleDateString("sv-SE");
  await page.getByLabel("Týden").fill(monday);
  const week = section(page, "Rozvrh");
  await expect(week.locator("tbody tr").filter({ hasText: `Žák ${first.id}` })).toHaveCount(1);

  page.on("dialog", (dialog) => dialog.accept());
  await fill(section(page, "Zrušit dny učitele"), { teacher_id: when.teacher_id, first: monday }, "Zrušit dny učitele");
  await expect(week.locator("tbody tr").filter({ hasText: `Žák ${first.id}` })).toContainText("zrušil učitel");
});
