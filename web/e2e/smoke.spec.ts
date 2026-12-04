import { expect, test } from "@playwright/test";

test("001 A1: the web page opens through the gateway", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Přihlášení" })).toBeVisible();
});
