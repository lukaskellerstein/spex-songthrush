// US8: confirmation for the next term; one confirms, one lapses; one leaves.
import { expect, test } from "@playwright/test";
import { section, signOut } from "./helpers";
import { asOffice, asParent, call, family, isoDay, setClock, smallSchool } from "./school";

test.afterEach(() => setClock("reset"));

test("a confirmed child keeps the time, the other place is released", async ({ page }) => {
  test.setTimeout(150_000); // the lapse job runs once a minute
  await asOffice(page);
  const school = await smallSchool(page);
  const first = (await call<{ id: string; school_year_id: string; first_day: string; last_day: string }[]>(page, "school/terms"))[0];
  const next = await call(page, "school/terms", { school_year_id: first.school_year_id, number: 2, first_day: isoDay(170), last_day: isoDay(260) });
  const stays = await family(page);
  const goes = await family(page);
  for (const [who, start] of [[stays, "09:00"], [goes, "10:00"]] as const) {
    await call(page, "school/enrolments", {
      student_id: who.student.id, course_id: school.course.id, term_id: first.id,
      teacher_id: school.teacher.id, room_id: school.rooms[0].id, weekday: 4, start,
    });
  }
  await page.goto("/");
  await page.getByRole("link", { name: "Další pololetí" }).click();
  await page.locator('[name="term"]').selectOption(next.id);
  await page.locator('[name="confirm_by"]').fill(isoDay(20));
  await page.getByRole("button", { name: "Otevřít potvrzování" }).click();
  await expect(page.getByRole("status")).toBeVisible();
  await expect(section(page, "Zapsaní")).toContainText(`Žák ${goes.id}`);
  await signOut(page);

  await asParent(page, stays.email);
  await page.getByRole("link", { name: "Pokračování" }).click();
  await page.getByRole("button", { name: "Potvrdit", exact: true }).click();
  await expect(page.getByRole("button", { name: "Potvrdit", exact: true })).toHaveCount(0);
  await signOut(page);

  setClock(`${isoDay(21)}T08:00`);
  await page.context().clearCookies();
  await asOffice(page);
  const states = async () =>
    (await call<{ student: string; state: string }[]>(page, `school/enrolments?term_id=${next.id}`))
      .filter((e) => [stays.id, goes.id].some((id) => e.student === `Žák ${id}`))
      .map((e) => `${e.student === `Žák ${stays.id}` ? "stays" : "goes"}:${e.state}`)
      .sort();
  await expect.poll(states, { timeout: 90_000, intervals: [3_000] }).toEqual(["goes:lapsed", "stays:active"]);

  await page.goto("/");
  await page.getByRole("link", { name: "Další pololetí" }).click();
  await page.locator('[name="term"]').selectOption(first.id);
  page.once("dialog", (dialog) => dialog.accept());
  const row = page.getByRole("row", { name: new RegExp(`Žák ${goes.id}`) });
  await row.getByRole("button", { name: "Odchází" }).click();
  await expect(row).toContainText("ukončeno");
});
