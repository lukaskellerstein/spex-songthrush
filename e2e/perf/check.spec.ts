// SC-008: everyday screens within 2 seconds at full size. SC-004: the term's invoice run.
import { expect, test } from "@playwright/test";
import { DIRECTOR, signIn } from "../tests/helpers";
import { call } from "../tests/school";

const SCREENS = ["/timetable", "/families", "/applications", "/billing", "/overview", "/unmarked", "/instruments", "/continuation", "/messages"];

test("screens and the invoice run at full size", async ({ page }) => {
  await signIn(page, DIRECTOR.email, DIRECTOR.password);
  const times: Record<string, number> = {};
  for (const path of SCREENS) {
    const started = Date.now();
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    // "networkidle" waits for half a second of silence, which is not part of the screen.
    times[path] = Date.now() - started - 500;
  }
  console.log("screens (ms):", JSON.stringify(times));
  const term = (await call<{ id: string; number: number }[]>(page, "school/terms")).find((t) => t.number === 1)!;
  const started = Date.now();
  const made = await call<{ numbers: string[] }>(page, "billing/invoice-runs", { term_id: term.id });
  console.log(`invoice run: ${made.numbers.length} invoices in ${Date.now() - started} ms`);
  expect(made.numbers.length).toBeGreaterThan(150);
  expect(Object.entries(times).filter(([, ms]) => ms > 2000)).toEqual([]);
});
