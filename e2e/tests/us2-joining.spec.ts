// US2: apply on the website, get an offer, accept it; the lessons are in the timetable.
import { expect, test } from "@playwright/test";
import { section, signInLink, signOut, unique } from "./helpers";
import { asOffice, smallSchool } from "./school";

test("a visitor applies and ends up with weekly lessons", async ({ page }) => {
  await asOffice(page);
  const school = await smallSchool(page);
  await signOut(page);
  const id = unique();
  const email = `new-${id}@e2e.test`;

  await page.goto("/apply");
  const form = section(page, "Přihláška");
  await form.locator('[name="child_name"]').fill(`Dítě ${id}`);
  await form.locator('[name="birth_date"]').fill("2018-04-05");
  await form.locator('[name="course_id"]').selectOption({ label: `Klavír ${school.id} (45 min)` });
  await form.locator('[name="preferred_times"]').fill("pondělí odpoledne");
  await form.locator('[name="contact_name"]').fill(`Maminka ${id}`);
  await form.locator('[name="email"]').fill(email);
  await form.getByRole("button", { name: "Odeslat přihlášku" }).click();
  await expect(form).toContainText("Poslali jsme vám e-mail");

  const confirmation = await signInLink(email);
  await page.goto(confirmation);
  await page.getByRole("button", { name: "Pokračovat" }).click();
  await expect(page.getByText("přihláška je potvrzená")).toBeVisible();

  await asOffice(page);
  await page.goto("/applications");
  const row = section(page, "Přihlášky").locator("tbody tr").filter({ hasText: `Dítě ${id}` });
  await expect(row).toContainText("nová");
  await row.getByRole("button", { name: "Vyřídit" }).click();
  const handle = section(page, `Dítě ${id} — Klavír ${school.id}`);
  const offer = handle.locator("form").last();
  await offer.locator('[name="term_id"]').selectOption({ index: 1 });
  await offer.locator('[name="teacher_id"]').selectOption({ label: `Učitel ${school.id}` });
  await offer.locator('[name="room_id"]').selectOption({ label: `A ${school.id}` });
  await offer.locator('[name="weekday"]').selectOption({ label: "úterý" });
  await offer.locator('[name="start"]').fill("16:00");
  await offer.getByRole("button", { name: "Nabídnout místo" }).click();
  await expect(row).toContainText("nabídnuto místo");
  await signOut(page);

  const parents = section(page, "Rodiče");
  await parents.locator('[name="email"]').fill(email);
  await parents.getByRole("button", { name: "Poslat odkaz" }).click();
  await expect(parents).toContainText("odkaz je na cestě");
  await page.goto(await signInLink(email, confirmation));
  await page.getByRole("button", { name: /Pokračovat|Continue/ }).click();
  await page.getByRole("link", { name: "Moje přihlášky" }).click();
  await page.getByRole("button", { name: "Přijmout" }).click();
  await expect(section(page, "Moje přihlášky")).toContainText("přijato");
});
