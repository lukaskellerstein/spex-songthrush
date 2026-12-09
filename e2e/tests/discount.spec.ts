// Spec 004, User Story 4: the family discount of each term is shown to the office and set by the
// director. (That a term with sent invoices refuses a change is checked by the API tests.)
import { expect, test } from "@playwright/test";
import { DIRECTOR, fill, section, signIn, signOut } from "./helpers";
import { asOffice, call, discountRule, isoDay, smallSchool } from "./school";

type Term = { id: string; school_year_id: string; year_label: string; number: number };

test("the office reads the sibling discount and the director changes it", async ({ page }) => {
  await asOffice(page);
  await smallSchool(page);
  const terms = await call<Term[]>(page, "school/terms");
  const first = terms[0];
  // Term 2 is not invoiced by any other journey, so its rule can be changed here.
  const second = terms.find((t) => t.number === 2)
    ?? await call<Term>(page, "school/terms", { school_year_id: first.school_year_id, number: 2, first_day: isoDay(170), last_day: isoDay(260) });
  await signOut(page);

  await signIn(page, DIRECTOR.email, DIRECTOR.password);
  await discountRule(page, first);
  await discountRule(page, { id: second.id, school_year_id: first.school_year_id, number: 2 });
  await page.getByRole("link", { name: "Ceny" }).click();
  const panel = section(page, "Sourozenecká sleva");
  await expect(panel).toBeVisible();
  const row = panel.locator("tr", { hasText: "10 %" });
  await expect(row.first()).toBeVisible();

  // The director sets term 2 to the new rule: 15 % on courses and instrument rent.
  await fill(panel, { school_year_id: first.year_label, term_number: "2", percent: "15", covers_rent: true });
  const changed = panel.locator("tr", { hasText: "15 %" });
  await expect(changed.first()).toContainText("ano");
  await expect(changed.first()).toContainText("Lze měnit");
  await signOut(page);

  // The office reads it and has no form.
  await asOffice(page);
  await page.getByRole("link", { name: "Ceny" }).click();
  await expect(section(page, "Sourozenecká sleva")).toContainText("15 %");
  await expect(section(page, "Sourozenecká sleva").locator("form")).toHaveCount(0);
});
