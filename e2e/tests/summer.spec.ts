// Summer course (specs/003-summer-course, quickstart 1–8): publish, a new family books with one
// link, too few children means the money goes back, enough means the course goes ahead.
import { expect, test, type Page } from "@playwright/test";
import { section, signIn, signInLink, signOut, unique, written, PASSWORD } from "./helpers";
import { asOffice, asParent, call, family, isoDay, monday, setClock, smallSchool } from "./school";

test.afterEach(() => setClock("reset"));

const bornYearsAgo = (years: number) => isoDay(-years * 365 - 120);

async function hallSchool(page: Page) {
  const school = await smallSchool(page);
  const hall = await call(page, "school/rooms", { building_id: school.building.id, name: `Sál ${school.id}`, capacity: 20, is_hall: true });
  return { ...school, hall };
}

/** One signed-in parent books and pays for each action, one new child each. */
async function bookSiblings(page: Page, course: string, actions: string[]) {
  for (const [index, action] of actions.entries()) {
    const held = await call<{ booking_id: string }>(page, `school/summer/courses/${course}/bookings`, { child_name: `Sourozenec ${index}`, birth_date: bornYearsAgo(9) });
    const started = await call<{ redirect_url: string }>(page, `billing/summer/bookings/${held.booking_id}/card-payments`, {});
    await page.request.post(`${started.redirect_url}/${action}`, { headers: { "X-Requested-With": "e2e" }, maxRedirects: 0 });
  }
}

const booked = (page: Page, course: string) => async () => (await call<{ booked: number }>(page, `school/summer/courses/${course}`)).booked;

test("too few children: cancelled and refunded; enough: going ahead", async ({ page }) => {
  test.setTimeout(240_000);
  page.on("dialog", (dialog) => dialog.accept());
  const office = await asOffice(page);
  const school = await hallSchool(page);
  const name = `Léto ${school.id}`;

  // The office creates it; without a price it is not published.
  await page.getByRole("link", { name: "Letní kurz" }).click();
  const form = section(page, "Nový letní kurz");
  await form.locator('[name="name_cs"]').fill(name);
  await form.locator('[name="name_en"]').fill(`Summer ${school.id}`);
  await form.locator('[name="first_day"]').fill(monday(8));
  await form.locator('[name="room_id"]').selectOption(school.hall.id);
  await form.locator('[name="teacher_id"]').selectOption(school.teacher.id);
  await form.getByRole("button", { name: "Uložit" }).click();
  const row = page.locator("tr", { hasText: name });
  await row.getByRole("button", { name: "Zveřejnit" }).click();
  await expect(page.getByRole("alert")).toContainText("cenu");
  await row.getByRole("button", { name: "Upravit" }).click();
  const edit = section(page, `Upravit: ${name}`);
  await edit.locator('[name="price"]').fill("3000");
  await edit.getByRole("button", { name: "Uložit" }).click();
  await expect(form).toBeVisible();
  await row.getByRole("button", { name: "Zveřejnit" }).click();
  await expect(row).toContainText("v nabídce");
  const course = (await call<{ id: string; name_cs: string }[]>(page, "school/summer/courses")).find((c) => c.name_cs === name)!.id;
  await signOut(page);

  // A family the school has never seen books with one emailed link.
  const email = `summer-${unique()}@e2e.test`;
  await page.goto("/summer");
  const about = section(page, name);
  await expect(about).toContainText("méně než 6 dětí");
  await about.locator('[name="contact_name"]').fill("Nová Rodina");
  await about.locator('[name="email"]').fill(email);
  await about.getByRole("button", { name: "Poslat odkaz" }).click();
  await expect(about).toContainText("Podívejte se do e-mailu");
  await page.goto(await signInLink(email));
  await page.getByRole("button", { name: "Pokračovat" }).click();
  await expect(page).toHaveURL(/\/summer$/);

  const book = section(page, `Rezervace místa: ${name}`);
  const pay = book.getByRole("button", { name: "Rezervovat a zaplatit 3000 Kč kartou" });
  await book.locator('[name="child_name"]').fill("Malá");
  await book.locator('[name="birth_date"]').fill(bornYearsAgo(6));
  await pay.click();
  await expect(book.getByRole("alert")).toContainText("Věk dítěte");
  await book.locator('[name="child_name"]').fill("Anička");
  await book.locator('[name="birth_date"]').fill(bornYearsAgo(9));
  await pay.click();
  await expect(page.getByRole("heading")).toContainText("ZKUŠEBNÍ PLATBA");
  await page.getByRole("button", { name: "Zaplatit", exact: true }).click();
  const mine = section(page, "Moje místa v letním kurzu");
  await expect(mine.locator("tr", { hasText: "Anička" })).toContainText("rezervováno", { timeout: 30_000 });
  await expect.poll(() => written("email", email).filter((t) => t.includes("Zaplaceno kartou")).length, { timeout: 20_000 }).toBe(1);

  // A payment that fails books nothing.
  await book.locator('[name="child"]').selectOption("new");
  await book.locator('[name="child_name"]').fill("Bedřich");
  await book.locator('[name="birth_date"]').fill(bornYearsAgo(8));
  await pay.click();
  await page.getByRole("button", { name: "Selhat" }).click();
  await expect(page.getByRole("alert")).toContainText("Platba neprošla");
  await expect(mine.locator("tbody")).not.toContainText("Bedřich", { timeout: 20_000 });
  await signOut(page);

  // Four more make five, one on a card whose refund will fail.
  await signIn(page, office, PASSWORD);
  const siblings = await family(page);
  await signOut(page);
  await asParent(page, siblings.email);
  await bookSiblings(page, course, ["pay", "pay", "pay", "pay-refund-fails"]);
  await signOut(page);
  await signIn(page, office, PASSWORD);
  await expect.poll(booked(page, course), { timeout: 30_000 }).toBe(5);
  await signOut(page);

  setClock(`${monday(7)}T09:00`);
  await page.context().clearCookies();
  await signIn(page, office, PASSWORD);
  await page.getByRole("link", { name: "Letní kurz" }).click();
  await expect(async () => {
    await page.reload();
    await expect(row).toContainText("zrušen", { timeout: 2_000 });
    await expect(section(page, "Peníze, které čekají na vás")).toContainText("Vrácení na kartu selhalo", { timeout: 2_000 });
  }).toPass({ timeout: 60_000 });
  for (const address of [email, siblings.email]) {
    await expect.poll(() => written("email", address).filter((t) => t.includes("se nekoná")).length, { timeout: 20_000 }).toBe(1);
  }
  await page.goto("/");
  await page.getByRole("link", { name: /peníze čekají na vaši akci/ }).click();
  await section(page, "Peníze, které čekají na vás").getByRole("button", { name: "Zkusit znovu" }).first().click();
  await expect
    .poll(async () => (await call<{ refund_state: string }[]>(page, `billing/summer/courses/${course}/money`)).map((m) => m.refund_state), { timeout: 30_000 })
    .toEqual(["done", "done", "done", "done", "done"]);

  // The next course gets its six.
  const second = await call(page, "school/summer/courses", { name_cs: `Druhé ${school.id}`, name_en: `Second ${school.id}`, first_day: monday(11), room_id: school.hall.id, teacher_id: school.teacher.id, price: 2500 });
  await call(page, `school/summer/courses/${second.id}/publish`, {});
  await signOut(page);
  await asParent(page, siblings.email);
  await bookSiblings(page, second.id, ["pay", "pay", "pay", "pay", "pay", "pay", "pay"]);
  await page.goto("/summer");
  const places = section(page, "Moje místa v letním kurzu").locator("tr", { hasText: `Druhé ${school.id}` });
  await expect(places.filter({ hasText: "rezervováno" })).toHaveCount(7, { timeout: 30_000 });
  // One of the seven is given up in time, which leaves six.
  await places.first().getByRole("button", { name: "Zrušit místo" }).click();
  await expect(places.filter({ hasText: "místo zrušeno" })).toHaveCount(1);
  await signOut(page);

  setClock(`${monday(10)}T09:00`);
  await page.context().clearCookies();
  await signIn(page, office, PASSWORD);
  await page.getByRole("link", { name: "Letní kurz" }).click();
  await expect(async () => {
    await page.reload();
    await expect(page.locator("tr", { hasText: `Druhé ${school.id}` })).toContainText("koná se", { timeout: 2_000 });
  }).toPass({ timeout: 60_000 });
  await signOut(page);
  await asParent(page, siblings.email);
  await page.goto("/summer");
  await expect(section(page, "Moje místa v letním kurzu")).toContainText("peníze nevracíme");
  await expect(page.getByRole("button", { name: "Zrušit místo" })).toHaveCount(0);
});

test.describe("in English on a phone", () => {
  test.use({ viewport: { width: 390, height: 800 }, locale: "en-GB" });

  test("a visitor reads the offer and the rule, and nothing sticks out", async ({ page }) => {
    // The shared sign-in helper reads the Czech page.
    await page.goto("/");
    await page.evaluate(() => localStorage.setItem("language", "cs"));
    await page.reload();
    await asOffice(page);
    const school = await hallSchool(page);
    const course = await call(page, "school/summer/courses", { name_cs: `Telefon ${school.id}`, name_en: `Phone ${school.id}`, first_day: monday(14), room_id: school.hall.id, teacher_id: school.teacher.id, price: 2000 });
    await call(page, `school/summer/courses/${course.id}/publish`, {});
    await signOut(page);
    await page.evaluate(() => localStorage.removeItem("language"));

    await page.goto("/summer");
    const offer = section(page, `Phone ${school.id}`);
    await expect(offer).toContainText("we cancel the course");
    await expect(offer.getByRole("button", { name: "Send me the link" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
  });
});
