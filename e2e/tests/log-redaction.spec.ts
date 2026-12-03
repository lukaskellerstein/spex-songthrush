// Makes its own traffic, then reads every container's log.
// Personal data and sign-in tokens must not be in any container's log (Principle III).
import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { signOut } from "./helpers";
import { asOffice, asParent, family } from "./school";

test("no address, name or sign-in link in the logs", async ({ page }) => {
  await asOffice(page);
  const parent = await family(page);
  // Refused by the database as well as by the check: such errors tend to quote values.
  const again = await page.request.post("/api/school/families", { data: { language: "cs", contacts: [{ name: "X", email: parent.email }] }, headers: { "X-Requested-With": "e2e" } });
  expect(again.status()).toBe(409);
  await signOut(page);
  const link = await asParent(page, parent.email);
  const logs = execFileSync("docker", ["compose", "logs", "--no-color"], { cwd: join(import.meta.dirname, "..", ".."), maxBuffer: 50_000_000 }).toString();
  expect(logs.length).toBeGreaterThan(100);
  for (const secret of [parent.email, `Rodič ${parent.id}`, link.split("#token=")[1]]) {
    expect(logs.split("\n").filter((line) => line.includes(secret))).toEqual([]);
  }
  expect(logs.match(/[\w.+-]+@e2e\.test/g) ?? []).toEqual([]);
});
