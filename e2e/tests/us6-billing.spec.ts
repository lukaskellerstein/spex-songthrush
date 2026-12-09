// US6: invoice two siblings, pay one family by statement file and one by card.
import { expect, test } from "@playwright/test";
import { DIRECTOR, section, signIn, signOut, written } from "./helpers";
import { asOffice, asParent, call, discountRule, family, smallSchool } from "./school";

test("invoice, statement file, card payment", async ({ page }) => {
  page.on("dialog", (dialog) => dialog.accept());
  await asOffice(page);
  const school = await smallSchool(page);
  const bank = await family(page);
  const card = await family(page);
  const sibling = await call(page, "school/students", { family_id: bank.familyId, name: `Sourozenec ${bank.id}`, birth_date: "2019-01-01" });
  const term = (await call<{ id: string; school_year_id: string; number: number }[]>(page, "school/terms"))[0];
  const short = await call(page, "school/courses", { kind: "individual", instrument: "piano", minutes: 30, name_cs: `Krátký ${school.id}`, name_en: `Short ${school.id}` });
  const enrol = (student: string, course: string, start: string) =>
    call(page, "school/enrolments", { student_id: student, course_id: course, term_id: term.id, teacher_id: school.teacher.id, room_id: school.rooms[0].id, weekday: 5, start });
  await enrol(bank.student.id, school.course.id, "09:00");
  await enrol(sibling.id, short.id, "10:00");
  await enrol(card.student.id, school.course.id, "11:00");
  await signOut(page);

  await signIn(page, DIRECTOR.email, DIRECTOR.password);
  await call(page, "billing/school-details", { name: "Zkušební škola", address: "Smyšlená 1", company_id: "00000000", bank_account: "000000/0000" }, "PUT");
  // Other journeys of the run have courses in this term too: every one needs a price.
  const catalog = await call<{ courses: { id: string }[] }>(page, "billing/catalog");
  await expect.poll(async () => (await call<{ courses: { id: string }[] }>(page, "billing/catalog")).courses.map((c) => c.id)).toContain(short.id);
  const all = await call<{ id: string }[]>(page, "school/courses");
  for (const course of all.length > catalog.courses.length ? all : catalog.courses) {
    await call(page, "billing/prices", { school_year_id: term.school_year_id, course_id: course.id, amount: course.id === short.id ? 5400 : 7800 }, "PUT");
  }
  await discountRule(page, term);
  await page.goto("/");
  await page.getByRole("link", { name: "Platby" }).click();
  const run = section(page, "Vystavení faktur");
  await run.locator('[name="term"]').selectOption(term.id);
  // The events may still be on their way to billing.
  await expect(async () => {
    await run.getByRole("button", { name: "Zkontrolovat" }).click();
    await expect(run.locator("tbody")).toContainText(`Sourozenec ${bank.id}`, { timeout: 3_000 });
    await expect(run.locator("tbody")).toContainText(`Žák ${card.id}`, { timeout: 3_000 });
  }).toPass({ timeout: 30_000 });
  await expect(run.locator("tr", { hasText: `Rodič ${bank.id}` })).toContainText("12660 Kč");
  await run.getByRole("button", { name: "Vystavit a odeslat" }).click();
  await expect(run.getByRole("status")).toBeVisible();

  const issued = section(page, "Vystavené faktury");
  const bankRow = issued.locator("tr", { hasText: `Rodič ${bank.id}` });
  const number = (await bankRow.getByRole("link").innerText()).trim();
  const day = new Date().toLocaleDateString("sv-SE");
  const file = `date;amount;currency;variable_symbol;account_name;message\n${day};12660.00;CZK;${number.replace("-", "")};Plátce;x\n${day};100.00;CZK;;Někdo ${bank.id};bez symbolu\n`;
  await page.locator('[name="statement"]').setInputFiles({ name: "vypis.csv", mimeType: "text/csv", buffer: Buffer.from(file) });
  await expect(section(page, "Bankovní výpis").getByRole("status")).toContainText("Spárováno: 1, k vyřešení: 1");
  await expect(bankRow).toContainText("zaplaceno");
  await expect(section(page, "Platby k vyřešení")).toContainText("bez symbolu");
  await expect.poll(() => written("email", bank.email).filter((t) => t.includes(number)).length, { timeout: 20_000 }).toBe(1);
  await signOut(page);

  await asParent(page, card.email);
  await page.getByRole("link", { name: "Faktury" }).click();
  await page.getByRole("button", { name: "Zaplatit kartou" }).click();
  await expect(page.getByRole("heading")).toContainText("ZKUŠEBNÍ PLATBA");
  await page.getByRole("button", { name: "Zaplatit" }).click();
  await expect(page.locator("tbody")).toContainText("zaplaceno");
});
