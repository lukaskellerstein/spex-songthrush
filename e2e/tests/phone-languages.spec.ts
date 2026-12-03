// FR-045: parent and teacher screens fit a phone, and parents get them in Czech or English.
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { PASSWORD, signIn, signOut } from "./helpers";
import { asOffice, asParent, call, family, smallSchool } from "./school";

const texts = JSON.parse(readFileSync(join(import.meta.dirname, "..", "..", "web", "src", "i18n", "en.json"), "utf8"));
// A text that was not translated shows as its key, such as "billing.family".
const KEY = new RegExp(`\\b(${[...new Set(Object.keys(texts).map((k) => k.split(".")[0]))].join("|")})\\.[a-z]\\w+`);

async function visitAll(page: Page, who: string) {
  const links = await page.locator("nav a").evaluateAll((all) => all.map((a) => a.getAttribute("href")!));
  expect(links.length, `${who} has screens`).toBeGreaterThan(1);
  for (const link of links) {
    await page.locator(`nav a[href="${link}"]`).first().click();
    await page.waitForLoadState("networkidle");
    const body = await page.locator("body").innerText();
    expect(body.match(KEY)?.[0] ?? "", `${who} ${link}: untranslated`).toBe("");
    const wider = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(wider, `${who} ${link}: wider than the phone by`).toBeLessThanOrEqual(1);
  }
}

test("parent screens in both languages and teacher screens on a phone", async ({ page }) => {
  test.setTimeout(120_000);
  await asOffice(page);
  const school = await smallSchool(page);
  const czech = await family(page, "cs");
  const english = await family(page, "en");
  const email = `phone-${school.id}-${czech.id}@e2e.test`;
  await call(page, "identity/accounts", { email, name: "T", role: "teacher", teacher_id: school.teacher.id, password: PASSWORD });
  await signOut(page);
  for (const [who, parent, word] of [["Czech parent", czech, "Odhlásit"], ["English parent", english, "Sign out"]] as const) {
    await asParent(page, parent.email);
    await expect(page.getByRole("button", { name: word })).toBeVisible();
    await visitAll(page, who);
    await signOut(page);
    await page.context().clearCookies();
  }
  // The browser remembers the last parent's English; the shared helper reads the Czech page.
  await page.evaluate(() => localStorage.clear());
  await signIn(page, email, PASSWORD);
  await visitAll(page, "teacher");
});
