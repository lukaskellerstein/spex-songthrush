// US1: set up the school and sign in; each role sees only its own.
import { expect, test } from "@playwright/test";
import { DIRECTOR, PASSWORD, fill, section, signIn, signInLink, signOut, unique } from "./helpers";

test("from an empty system to signed-in staff and parent", async ({ page }) => {
  const id = unique();
  const office = `office-${id}@e2e.test`;
  const teacher = `teacher-${id}@e2e.test`;
  const parent = `parent-${id}@e2e.test`;

  await signIn(page, DIRECTOR.email, DIRECTOR.password);
  await page.getByRole("link", { name: "Účty" }).click();
  await fill(section(page, "Účty"), { name: `Office ${id}`, email: office, role: "kancelář", password: PASSWORD });
  await signOut(page);

  await signIn(page, office, PASSWORD);
  await page.getByRole("link", { name: "Budovy a učebny" }).click();
  await fill(section(page, "Budovy"), { name: `Budova ${id}` });
  await fill(section(page, "Učebny"), { building_id: `Budova ${id}`, name: "Klavírní", capacity: "6", has_piano: true });
  await expect(section(page, "Učebny").locator("tbody")).toContainText("Klavírní");

  await page.getByRole("link", { name: "Kurzy" }).click();
  await fill(section(page, "Kurzy"), { kind: "individuální", instrument: "klavír", name_cs: `Klavír ${id}`, name_en: `Piano ${id}`, minutes: "45" });

  await page.getByRole("link", { name: "Učitelé" }).click();
  await fill(section(page, "Učitelé"), { name: `Teacher ${id}`, email: teacher });
  await page.getByRole("link", { name: "Účty" }).click();
  await fill(section(page, "Účty"), { name: `Teacher ${id}`, email: teacher, role: "učitel", teacher_id: `Teacher ${id}`, password: PASSWORD });

  await page.getByRole("link", { name: "Rodiny" }).click();
  await fill(section(page, "Nová rodina"), { language: "English", name: `Parent ${id}`, email: parent });
  await expect(section(page, "Rodiny").locator("tbody")).toContainText(parent);

  // The office reads prices and cannot change them.
  await page.getByRole("link", { name: "Ceny" }).click();
  await expect(section(page, "Ceny za pololetí")).toBeVisible();
  await expect(section(page, "Ceny za pololetí").locator("form")).toHaveCount(0);
  await signOut(page);

  await signIn(page, teacher, PASSWORD);
  await expect(page.getByRole("link", { name: "Rodiny" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Ceny" })).toHaveCount(0);
  await signOut(page);

  const form = section(page, "Rodiče");
  await form.locator('[name="email"]').fill(parent);
  await form.getByRole("button", { name: "Poslat odkaz" }).click();
  await expect(form).toContainText("odkaz je na cestě");
  const link = await signInLink(parent);
  await page.goto(link);
  await page.getByRole("button", { name: /Pokračovat|Continue/ }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Rodiny" })).toHaveCount(0);

  // The link works once only.
  await signOut(page);
  await page.goto(link);
  await page.getByRole("button", { name: /Pokračovat|Continue/ }).click();
  await expect(page.getByRole("alert")).toBeVisible();
});
