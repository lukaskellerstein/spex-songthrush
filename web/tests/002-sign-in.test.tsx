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

test("002 A3: opening the link does nothing until the parent presses the button", async () => {
  const calls: string[] = [];
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    calls.push(`${init?.method} ${url} ${init?.body ?? ""}`);
    return Response.json({ detail: "link_not_valid" }, { status: 401 });
  });
  window.localStorage?.clear?.();
  render(
    <LanguageProvider>
      <MemoryRouter initialEntries={["/parent/enter#abc"]}>
        <App />
      </MemoryRouter>
    </LanguageProvider>,
  );
  expect(calls.filter((c) => c.startsWith("POST"))).toEqual([]);
  await userEvent.click(screen.getByRole("button", { name: "Přihlásit se" }));
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(calls).toContain('POST /api/identity/parent/enter {"token":"abc"}');
});
