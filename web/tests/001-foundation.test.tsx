import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../src/App";
import { LanguageProvider } from "../src/i18n";
import cs from "../src/locales/cs.json";
import en from "../src/locales/en.json";

function open(path: string, me: object | null) {
  vi.stubGlobal("fetch", async (url: string) => {
    if (url === "/api/identity/me" && me) return Response.json(me);
    if (url === "/api/identity/accounts") return Response.json([]);
    return Response.json({ detail: "not_signed_in" }, { status: 401 });
  });
  render(
    <LanguageProvider>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </LanguageProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("001 A7: staff screens are Czech, also after English was chosen for parents", async () => {
  open("/parent", null);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Pro rodiče");
  await userEvent.selectOptions(screen.getByRole("combobox"), "en");
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("For parents");
  cleanup();
  open("/", null);
  expect((await screen.findByRole("heading")).textContent).toBe("Přihlášení");
});

test("001 A7: every parent-facing text exists in Czech and English", () => {
  const facing = (texts: object) =>
    Object.keys(texts).filter((key) => !key.startsWith("staff.")).sort();
  expect(facing(en)).toEqual(facing(cs));
});

test("001 A4: the menu shows each role only what it may open", async () => {
  for (const [role, sees] of [["director", true], ["office", true], ["teacher", false]] as const) {
    open("/", { id: "1", email: "a@example.test", name: "A", role, active: true });
    await screen.findByRole("heading", { name: "Vítejte" });
    expect(screen.queryByRole("link", { name: "Účty" }) !== null).toBe(sees);
    cleanup();
  }
});
