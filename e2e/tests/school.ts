// Set-up through the API, for journeys that are not about the set-up screens.
import { expect, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { DIRECTOR, PASSWORD, section, signIn, signInLink, signOut, unique } from "./helpers";

export async function call<T = { id: string }>(page: Page, path: string, body?: unknown, method = body ? "POST" : "GET"): Promise<T> {
  const response = await page.request.fetch(`/api/${path}`, { method, data: body, headers: { "X-Requested-With": "e2e" } });
  expect(response.ok(), `${method} ${path}: ${response.status()} ${await response.text()}`).toBeTruthy();
  return response.json();
}

export function isoDay(offsetDays: number): string {
  const date = new Date();
  date.setDate(date.getDate() + offsetDays);
  return date.toLocaleDateString("sv-SE");
}

/** The Monday `weeks` weeks from this one. */
export function monday(weeks: number): string {
  return isoDay(-((new Date().getDay() + 6) % 7) + 7 * weeks);
}

/** Signs the director in, makes an office account and signs it in. */
export async function asOffice(page: Page): Promise<string> {
  const email = `office-${unique()}@e2e.test`;
  await signIn(page, DIRECTOR.email, DIRECTOR.password);
  await call(page, "identity/accounts", { email, name: "Office", role: "office", password: PASSWORD });
  await signOut(page);
  await signIn(page, email, PASSWORD);
  return email;
}

/**
 * A building with two piano rooms, a teacher free all day and a piano course, in a term.
 * Terms may not overlap, so all journeys of one run share it.
 */
export async function smallSchool(page: Page) {
  const id = unique();
  const existing = await call<{ id: string; school_year_id: string; first_day: string; last_day: string }[]>(page, "school/terms");
  let term = existing[0];
  if (!term) {
    const year = await call(page, "school/years", { label: `Rok ${id}` });
    term = await call(page, "school/terms", { school_year_id: year.id, number: 1, first_day: monday(1), last_day: isoDay(150) });
  }
  const building = await call(page, "school/buildings", { name: `Dům ${id}` });
  const rooms = [];
  for (const name of ["A", "B"]) rooms.push(await call(page, "school/rooms", { building_id: building.id, name: `${name} ${id}`, capacity: 8, has_piano: true }));
  const teacher = await call(page, "school/teachers", { name: `Učitel ${id}`, email: `t-${id}@e2e.test` });
  for (let weekday = 0; weekday < 7; weekday++) {
    await call(page, "school/opening-hours", { building_id: building.id, weekday, opens: "08:00", closes: "20:00" });
    await call(page, "school/availability", { teacher_id: teacher.id, building_id: building.id, weekday, starts: "08:00", ends: "20:00" });
  }
  const course = await call(page, "school/courses", { kind: "individual", instrument: "piano", minutes: 45, name_cs: `Klavír ${id}`, name_en: `Piano ${id}` });
  return { id, term, building, rooms, teacher, course };
}

export async function family(page: Page, language = "cs") {
  const id = unique();
  const email = `parent-${id}@e2e.test`;
  const made = await call(page, "school/families", { language, contacts: [{ name: `Rodič ${id}`, email }] });
  const student = await call(page, "school/students", { family_id: made.id, name: `Žák ${id}`, birth_date: "2017-03-04" });
  return { id, email, familyId: made.id, student };
}

/** Moves the clock of the journeys' own system (e2e/run.sh sets which one that is). */
export function setClock(to: string) {
  execFileSync("docker", ["compose", "exec", "-T", "identity", "python", "-m", "common.clock_cli", to], {
    cwd: join(import.meta.dirname, "..", ".."),
    stdio: "pipe",
  });
}

/** Signs a parent in from the front page; returns the link used, to tell the next one apart. */
export async function asParent(page: Page, email: string, used = ""): Promise<string> {
  let link = "";
  // A family made a moment ago may not have its account yet: ask again, as a person would.
  await expect(async () => {
    await page.goto("/");
    const form = section(page, "Rodiče").or(section(page, "Parents"));
    await form.locator('[name="email"]').fill(email);
    await form.getByRole("button", { name: /Poslat odkaz|Send the link/ }).click();
    link = await signInLink(email, used, 3_000);
  }).toPass({ timeout: 30_000 });
  await page.goto(link);
  await page.getByRole("button", { name: /Pokračovat|Continue/ }).click();
  await expect(page.getByRole("button", { name: /Odhlásit|Sign out/ })).toBeVisible();
  return link;
}

/**
 * A term cannot be invoiced without a family discount (spec 004). Gives the term the old rule,
 * 10 % on courses, unless it has one already. Billing must know the term first.
 */
export async function discountRule(page: Page, term: { id: string; school_year_id: string; number: number }) {
  await expect.poll(async () => (await call<{ terms: { id: string }[] }>(page, "billing/catalog")).terms.map((t) => t.id)).toContain(term.id);
  const rules = await call<{ school_year_id: string; term_number: number }[]>(page, "billing/family-discounts");
  if (rules.some((r) => r.school_year_id === term.school_year_id && r.term_number === term.number)) return;
  await call(page, "billing/family-discounts", { school_year_id: term.school_year_id, term_number: term.number, percent: 10, covers_rent: false }, "PUT");
}
