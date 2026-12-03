import { expect, type Locator, type Page } from "@playwright/test";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

export const DIRECTOR = { email: "director@e2e.test", password: "e2e-director-password" };
export const PASSWORD = "e2e-staff-password";
const OUTBOX = join(import.meta.dirname, "..", ".run", "outbox", "email");

/** A suffix that keeps the data of one test run apart from another's. */
export const unique = () => Math.random().toString(36).slice(2, 8);

export async function signIn(page: Page, email: string, password: string) {
  await page.goto("/");
  const form = section(page, "Učitelé a kancelář");
  await form.locator('[name="email"]').fill(email);
  await form.locator('[name="password"]').fill(password);
  await form.getByRole("button", { name: "Přihlásit" }).click();
  await expect(page.getByRole("button", { name: "Odhlásit" })).toBeVisible();
}

export async function signOut(page: Page) {
  await page.getByRole("button", { name: /Odhlásit|Sign out/ }).click();
  await expect(page.getByRole("heading", { name: /Učitelé a kancelář|Teachers and office/ })).toBeVisible();
}

export function section(page: Page, title: string): Locator {
  return page.locator("section").filter({ has: page.getByRole("heading", { name: title, exact: true }) });
}

/** Fills a form by field name and sends it; select values are the visible labels. */
export async function fill(scope: Locator, values: Record<string, string | boolean>, button = "Uložit") {
  const form = scope.locator("form").filter({ has: scope.page().getByRole("button", { name: button, exact: true }) }).last();
  for (const [name, value] of Object.entries(values)) {
    const field = form.locator(`[name="${name}"]`);
    if (typeof value === "boolean") await field.setChecked(value);
    else if ((await field.evaluate((e) => e.tagName)) === "SELECT") await field.selectOption({ label: value });
    else await field.fill(value);
  }
  const answered = scope.page().waitForResponse((r) => r.request().method() !== "GET" && r.url().includes("/api/"));
  await form.getByRole("button", { name: button, exact: true }).click();
  const response = await answered;
  expect(response.ok(), `${response.url()} answered ${response.status()}`).toBeTruthy();
}

/** The sign-in link from the newest email written for the address, other than `used`. */
export async function signInLink(email: string, used = "", timeout = 20_000): Promise<string> {
  let link = "";
  await expect
    .poll(() => {
      // The folder appears with the first email.
      const names = existsSync(OUTBOX) ? readdirSync(OUTBOX).filter((name) => name.endsWith(".eml")) : [];
      const found = names
        .map((name) => join(OUTBOX, name))
        .sort((a, b) => statSync(a).mtimeMs - statSync(b).mtimeMs)
        .map((path) => readFileSync(path, "utf8"))
        .filter((text) => text.includes(`To: ${email}`))
        .map((text) => text.match(/http\S+#token=[\w-]+/)?.[0])
        .filter((found) => found && found !== used);
      link = found.at(-1) ?? "";
      return link;
    }, { timeout })
    .not.toBe("");
  return link;
}

/** The texts of the messages written for one address or number. */
export function written(kind: "email" | "sms", to: string): string[] {
  const folder = join(OUTBOX, "..", kind);
  if (!existsSync(folder)) return [];
  return readdirSync(folder)
    .filter((name) => !name.startsWith("."))
    .map((name) => readFileSync(join(folder, name), "utf8"))
    .filter((text) => text.includes(to));
}
