// US8: confirmation for the next term; one confirms, one lapses; one leaves.
import { expect, test } from "@playwright/test";
import { DIRECTOR, section, signIn, signOut } from "./helpers";
import { asOffice, asParent, call, discountRule, family, isoDay, setClock, smallSchool } from "./school";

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

type Term = { id: string; school_year_id: string; number: number };
type Owing = { family_id: string; number: string; owed: string; due_on: string };

test("an invoice 30 days overdue stops the confirmation until it is paid", async ({ page }) => {
  test.setTimeout(240_000); // the overdue job runs once a minute
  await asOffice(page);
  const school = await smallSchool(page);
  const terms = await call<Term[]>(page, "school/terms");
  const first = terms[0];
  // Terms may not overlap: use the next one if the journey above has made it.
  const next = terms.find((t) => t.number === 2)
    ?? await call(page, "school/terms", { school_year_id: first.school_year_id, number: 2, first_day: isoDay(170), last_day: isoDay(260) });
  const owes = await family(page);
  const paid = await family(page);
  for (const [who, start] of [[owes, "11:00"], [paid, "12:00"]] as const) {
    await call(page, "school/enrolments", {
      student_id: who.student.id, course_id: school.course.id, term_id: first.id,
      teacher_id: school.teacher.id, room_id: school.rooms[0].id, weekday: 3, start,
    });
  }
  await call(page, `school/terms/${next.id}/confirmation`, { confirm_by: isoDay(80) });
  await signOut(page);

  await signIn(page, DIRECTOR.email, DIRECTOR.password);
  await call(page, "billing/school-details", { name: "Zkušební škola", address: "Smyšlená 1", company_id: "00000000", bank_account: "000000/0000" }, "PUT");
  await expect.poll(async () => (await call<{ courses: { id: string }[] }>(page, "billing/catalog")).courses.map((c) => c.id)).toContain(school.course.id);
  for (const course of await call<{ id: string }[]>(page, "school/courses")) {
    await call(page, "billing/prices", { school_year_id: first.school_year_id, course_id: course.id, amount: 7800 }, "PUT");
  }
  await discountRule(page, first);
  await expect.poll(async () => {
    const preview = await call<{ invoices: { family_id: string }[] }>(page, "billing/invoice-runs/preview", { term_id: first.id });
    return preview.invoices.map((i) => i.family_id).filter((id) => [owes.familyId, paid.familyId].includes(id)).length;
  }, { timeout: 30_000 }).toBe(2);
  await call(page, "billing/invoice-runs", { term_id: first.id });
  const issued = await call<{ family_id: string; number: string; total: number }[]>(page, "billing/invoices");
  const settled = issued.find((i) => i.family_id === paid.familyId)!;
  const day = isoDay(0);
  const file = `date;amount;currency;variable_symbol;account_name;message\n${day};${settled.total}.00;CZK;${settled.number.replace("-", "")};Plátce;x\n`;
  const loaded = await page.request.post("/api/billing/statements", {
    headers: { "X-Requested-With": "e2e" },
    multipart: { file: { name: "vypis.csv", mimeType: "text/csv", buffer: Buffer.from(file) } },
  });
  expect(loaded.status()).toBe(201);
  await signOut(page);

  setClock(`${isoDay(45)}T08:00`);
  await page.context().clearCookies();
  // The school hears of it when billing's job next runs, up to a minute later (research R1).
  const used = await asParent(page, owes.email);
  await expect.poll(async () => (await call<{ blocked: boolean }>(page, "school/my/makeup-rights")).blocked, { timeout: 90_000, intervals: [3_000] }).toBe(true);
  await signOut(page);
  await asOffice(page);
  const owing = async () => (await call<Owing[]>(page, "billing/unpaid")).find((i) => i.family_id === owes.familyId);
  const invoice = (await owing())!;
  const state = async () =>
    (await call<{ student: string; state: string }[]>(page, `school/enrolments?term_id=${next.id}`))
      .find((e) => e.student === `Žák ${owes.id}`)!.state;
  const row = (id: string) => page.getByRole("row", { name: new RegExp(`Žák ${id}`) });
  const list = async () => {
    await page.goto("/");
    await page.getByRole("link", { name: "Další pololetí" }).click();
    await page.locator('[name="term"]').selectOption(next.id);
  };

  // The office sees who owes, and cannot confirm for them.
  await list();
  await expect(row(owes.id)).toContainText(`${invoice.number}: ${invoice.owed} Kč`);
  await expect(row(owes.id)).toContainText(invoice.due_on);
  await expect(row(paid.id)).not.toContainText("Kč");
  await row(owes.id).getByRole("button", { name: "Potvrdit", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("30 dní po splatnosti");
  await signOut(page);

  // The parent, on a phone, reads what to pay and cannot confirm.
  const desktop = page.viewportSize()!;
  await page.setViewportSize({ width: 390, height: 844 });
  await asParent(page, owes.email, used);
  await page.getByRole("link", { name: "Pokračování" }).click();
  await expect(page.getByRole("alert")).toContainText(invoice.number);
  await page.getByRole("button", { name: "Potvrdit", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveCount(2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);

  // Paying puts it back, with nothing else to do.
  await page.getByRole("link", { name: "Faktury" }).click();
  await page.getByRole("row", { name: new RegExp(invoice.number) }).getByRole("button", { name: "Zaplatit kartou" }).click();
  await page.getByRole("button", { name: "Zaplatit" }).click();
  await expect(page.locator("tbody")).toContainText("zaplaceno");
  await page.getByRole("link", { name: "Pokračování" }).click();
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(async () => {
    await page.getByRole("button", { name: "Potvrdit", exact: true }).click();
    await expect(page.getByRole("button", { name: "Potvrdit", exact: true })).toHaveCount(0, { timeout: 3_000 });
  }).toPass({ timeout: 60_000 });
  expect(await state()).toBe("active");
  await signOut(page);

  await page.setViewportSize(desktop);
  await asOffice(page);
  await list();
  await expect(row(owes.id)).not.toContainText(invoice.number);
});
