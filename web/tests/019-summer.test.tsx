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

test("019 A4: a visitor books and pays on a public page", async () => {
  const sent: string[] = [];
  vi.stubGlobal("fetch", async (url: string) => {
    sent.push(url);
    if (url === "/api/school/public/summer")
      return Response.json([{ id: "c1", start: "2027-07-12", end: "2027-07-16", from: "09:00",
        to: "12:00", min_age: 7, max_age: 12, price: 3000, places_left: 12 }]);
    if (url === "/api/school/public/summer/c1/book") return Response.json({ booking_id: "b1", amount: 3000 });
    if (url === "/api/billing/public/summer/b1/card") return Response.json({ url: "", amount: 3000 });
    if (url === "/api/billing/public/summer/b1/finish") return Response.json({ status: "paid" });
    return Response.json({ detail: "not_signed_in" }, { status: 401 });
  });
  render(
    <LanguageProvider>
      <MemoryRouter initialEntries={["/parent/summer"]}>
        <App />
      </MemoryRouter>
    </LanguageProvider>,
  );
  const type = async (label: string, value: string) => userEvent.type(screen.getByLabelText(label), value);
  await screen.findByRole("button", { name: "Rezervovat a zaplatit kartou" });
  await type("Jméno rodiče", "Jana");
  await type("Váš e-mail", "jana@example.test");
  await type("Telefon", "600000000");
  await type("Jméno dítěte", "Anna");
  await type("Příjmení dítěte", "Nová");
  await type("Datum narození", "2018-03-01");
  await userEvent.click(screen.getByRole("checkbox"));
  await userEvent.click(screen.getByRole("button", { name: "Rezervovat a zaplatit kartou" }));
  await userEvent.click(await screen.findByRole("button", { name: "Zaplatit (zkouška)" }));
  expect((await screen.findByRole("status")).textContent).toContain("rezervované");
  expect(sent).toContain("/api/billing/public/summer/b1/finish");
});
