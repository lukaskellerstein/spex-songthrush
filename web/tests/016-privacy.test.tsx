import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../src/App";
import { LanguageProvider } from "../src/i18n";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("016 A5: the privacy notice is reachable from the parent pages in Czech and English", async () => {
  vi.stubGlobal("fetch", async () => Response.json({ detail: "not_signed_in" }, { status: 401 }));
  window.localStorage?.clear?.();
  render(
    <LanguageProvider>
      <MemoryRouter initialEntries={["/parent"]}>
        <App />
      </MemoryRouter>
    </LanguageProvider>,
  );
  await userEvent.click(screen.getAllByRole("link", { name: "Zpracování osobních údajů" })[0]);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Zpracování osobních údajů");
  await userEvent.selectOptions(screen.getByRole("combobox"), "en");
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Privacy notice");
});
