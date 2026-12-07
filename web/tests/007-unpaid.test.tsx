import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { LanguageProvider } from "../src/i18n";
import { GoOn } from "../src/parent/Reenrolment";
import { Reenrolment } from "../src/staff/Reenrolment";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const answer = {
  id: "1", student: "Anna X", course_cs: "Housle", course_en: "Violin", answer: "waiting",
  deadline: "2027-01-15", time: null, unpaid: true,
};

function show(page: React.ReactNode, body: unknown) {
  vi.stubGlobal("fetch", async (url: string) => Response.json(String(url).includes("reenrolment") ? body : []));
  render(
    <LanguageProvider>
      <MemoryRouter>{page}</MemoryRouter>
    </LanguageProvider>,
  );
}

test("007 A5: the office list marks an unpaid family", async () => {
  show(<Reenrolment />, [{ id: "r", deadline: "2027-01-15", answers: [answer] }]);
  expect(await screen.findByText(/po splatnosti/)).toBeTruthy();
});

test("007 A6: the parent page says why and offers only to stop", async () => {
  show(<GoOn />, [answer]);
  expect((await screen.findByRole("alert")).textContent).toContain("po splatnosti");
  expect(screen.queryByRole("button", { name: "Pokračujeme" })).toBeNull();
  expect(screen.getByRole("button", { name: "Nepokračujeme" })).toBeTruthy();
});
