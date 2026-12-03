import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { ClosedMonth, Instrument, InvoiceDocument, Rental, TeacherRates } from "../api/billing";
import { error, fakeApi, me, renderAt, type Call } from "./server";

const changes = (calls: Call[]) => calls.filter((c) => c.method !== "GET");
const form = async (name: string | RegExp) => within(await screen.findByRole("form", { name }));
const card = async (name: string | RegExp) => within(await screen.findByRole("region", { name }));
const confirmed = (answer = true) => {
  const confirm = vi.fn((_question: string) => answer);
  vi.stubGlobal("confirm", confirm);
  return confirm;
};
const plain = (element: Element) => element.textContent!.replace(/ /g, " ");

const violin: Instrument = {
  id: "n1",
  number: "V-01",
  kind: "violin",
  size: "3/4",
  condition: "dobrý",
  state: "available",
};
const rental: Rental = {
  id: "r1",
  instrument_id: "n1",
  instrument_cs: "Housle 3/4, č. V-01",
  instrument_en: "Violin 3/4, no. V-01",
  family_id: "f1",
  family_name: "Novákovi",
  student_name: "Eliška",
  term_name_cs: "2026/27, 1. pololetí",
  term_name_en: "2026/27, term 1",
  rented_on: "2026-09-01",
  returned_on: null,
  returned_good: null,
  return_note: null,
  deposit: "not_billed",
  deposit_repaid_on: null,
  deposit_repaid_note: null,
  deletable: false,
};
const rentable = [
  {
    term_id: "t1",
    name_cs: "2026/27, 1. pololetí",
    students: [{ student_id: "s1", student_name: "Eliška", family_name: "Novákovi" }],
  },
];

describe("the office's instruments", () => {
  const routes = {
    "GET /billing/instruments": { body: [violin] },
    "GET /billing/rentals": { body: [] },
    "GET /billing/rentable": { body: rentable },
  };

  it("records an instrument, with a size for violins only", async () => {
    const calls = fakeApi(me("office"), { ...routes, "POST /billing/instruments": error(409, "instrument_number_taken") });
    renderAt("/office/instruments");
    const add = await form("Nový nástroj");
    await userEvent.type(add.getByLabelText("Evidenční číslo"), "F-1");
    await userEvent.selectOptions(add.getByLabelText("Druh"), "flute");
    expect(add.queryByLabelText("Velikost")).toBeNull();
    await userEvent.type(add.getByLabelText("Stav nástroje (popis)"), "nová");
    await userEvent.click(add.getByRole("button", { name: "Přidat nástroj" }));
    expect((await add.findByRole("alert")).textContent).toContain("už má jiný nástroj");
    expect(changes(calls)[0].body).toEqual({ number: "F-1", kind: "flute", size: null, condition: "nová" });
  });

  it("confirms a save that changed the instrument and shows what was stored", async () => {
    let shown: Instrument = violin;
    const calls = fakeApi(me("office"), {
      ...routes,
      "GET /billing/instruments": () => ({ body: [shown] }),
      "PUT /billing/instruments/n1": () => {
        shown = { ...violin, condition: "po opravě", state: "repair" };
        return { body: shown };
      },
    });
    renderAt("/office/instruments");
    const edit = await form("Upravit nástroj V-01");
    const condition = () => within(screen.getByRole("form", { name: "Upravit nástroj V-01" }));
    await userEvent.clear(edit.getByLabelText("Stav nástroje (popis)"));
    await userEvent.type(edit.getByLabelText("Stav nástroje (popis)"), "  po opravě ");
    await userEvent.selectOptions(edit.getByLabelText("Dostupnost"), "repair");
    await userEvent.click(edit.getByRole("button", { name: "Uložit", hidden: true }));
    expect((await screen.findByRole("status")).textContent).toBe("Uloženo.");
    expect(changes(calls)[0].body).toMatchObject({ condition: "  po opravě ", state: "repair" });
    // The form holds what the server stored, not what was typed.
    expect((condition().getByLabelText("Stav nástroje (popis)") as HTMLInputElement).value).toBe("po opravě");
    expect((condition().getByLabelText("Dostupnost") as HTMLSelectElement).value).toBe("repair");
    // Another change takes the confirmation away.
    await userEvent.selectOptions(condition().getByLabelText("Dostupnost"), "available");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("asks before renting to a student of a term", async () => {
    const calls = fakeApi(me("office"), { ...routes, "POST /billing/instruments/n1/rent": { body: rental } });
    const confirm = confirmed(false);
    renderAt("/office/instruments");
    const rent = await form("Zapůjčit nástroj V-01");
    await rent.findByRole("option", { name: "2026/27, 1. pololetí" });
    await userEvent.selectOptions(rent.getByLabelText("Od pololetí"), "t1");
    await userEvent.selectOptions(rent.getByLabelText("Žák"), "s1");
    const button = rent.getByRole("button", { name: "Zapůjčit", hidden: true });
    await userEvent.click(button);
    expect(confirm).toHaveBeenCalledOnce();
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(button);
    await waitFor(() => expect(changes(calls)[0].body).toEqual({ student_id: "s1", term_id: "t1" }));
  });

  it("records a return and then the repaid deposit, asking first", async () => {
    let shown: Rental = rental;
    const calls = fakeApi(me("office"), {
      ...routes,
      "GET /billing/rentals": () => ({ body: [shown] }),
      "POST /billing/rentals/r1/return": () => {
        shown = { ...rental, returned_on: "2026-10-01", returned_good: true, deposit: "to_repay" };
        return { body: shown };
      },
      "POST /billing/rentals/r1/deposit-repaid": () => {
        shown = { ...shown, deposit: "repaid", deposit_repaid_on: "2026-10-02" };
        return { body: shown };
      },
    });
    confirmed();
    renderAt("/office/instruments");
    const back = await form(/^Vrácení: Housle/);
    await userEvent.selectOptions(back.getByLabelText("Výsledek kontroly"), "good");
    await userEvent.type(back.getByLabelText("Stav nástroje (popis)"), "v pořádku");
    await userEvent.click(back.getByRole("button", { name: "Zaznamenat vrácení", hidden: true }));
    const repay = await form("Zaznamenat vrácení kauce");
    expect(changes(calls)[0].body).toMatchObject({ good: true, condition: "v pořádku", repair: false });
    await userEvent.click(repay.getByRole("button"));
    expect(await screen.findByText(/Kauce vrácena pá 2\. 10\. 2026/)).toBeTruthy();
    expect(changes(calls)[1].body).toEqual({ note: null });
    expect(screen.queryByRole("form", { name: "Zaznamenat vrácení kauce" })).toBeNull();
  });
});

describe("rates and rental prices", () => {
  const teachers: TeacherRates[] = [
    { teacher_id: "u1", name: "Jana", active: true, rates: [{ valid_from: "2026-09-01", individual: 400, group: 600 }] },
  ];
  const routes = {
    "GET /billing/rental-prices": { body: { rent: 900, deposit: 2000 } },
    "GET /billing/teacher-rates": { body: teachers },
  };

  it.each(["/office/rates", "/director/rates"])("lets the director edit at %s", async (path) => {
    const calls = fakeApi(me("director"), {
      ...routes,
      "PUT /billing/rental-prices": { body: { rent: 1000, deposit: 2000 } },
      "PUT /billing/teachers/u1/rates": { body: teachers[0] },
    });
    renderAt(path);
    const prices = await form("Nájemné a kauce");
    await userEvent.clear(prices.getByLabelText("Nájemné za pololetí (Kč)"));
    await userEvent.type(prices.getByLabelText("Nájemné za pololetí (Kč)"), "1000");
    await userEvent.click(prices.getByRole("button"));
    await waitFor(() => expect(changes(calls)[0].body).toEqual({ rent: 1000, deposit: 2000 }));
    const rate = await form("Sazby: Jana");
    await userEvent.click(rate.getByRole("button", { hidden: true }));
    await waitFor(() => expect(changes(calls)[1].body).toMatchObject({ individual: 400, group: 600 }));
  });

  it("only shows them to the office", async () => {
    fakeApi(me("office"), routes);
    renderAt("/office/rates");
    const jana = await card("Jana");
    expect(plain(jana.getByRole("table"))).toContain("400 Kč");
    expect(screen.queryByRole("form")).toBeNull();
    expect(screen.getByText("Mění jen ředitel.")).toBeTruthy();
  });
});

describe("closing a month", () => {
  const closed: ClosedMonth = {
    month: "2020-10",
    closed_on: "2020-11-02",
    rows: [{ teacher_id: "u1", teacher_name: "Jana", individual_minutes: 120, group_minutes: 105, pay: 2050 }],
  };

  it("shows the figures and offers the file", async () => {
    fakeApi(me("office"), { "GET /billing/months": { body: [closed] } });
    renderAt("/office/pay");
    const month = await card("říjen 2020");
    expect(plain(month.getByRole("table"))).toContain("2,001,753,752 050 Kč");
    expect(month.getByRole("link").getAttribute("href")).toBe("/api/billing/months/2020-10/pay.csv");
  });

  it("asks first and lists what stands in the way", async () => {
    let answer = error(409, "month_unmarked", {
      lessons: [{ lesson_id: "l1", date: "2026-10-05", start: "15:00", teacher_id: "u1", teacher_name: "Jana" }],
    });
    const calls = fakeApi(me("office"), { "GET /billing/months": { body: [] } });
    const original = globalThis.fetch;
    vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
      if (init.method !== "POST") return original(url, init);
      calls.push({ method: "POST", path: url, body: undefined, headers: {} });
      return new Response(JSON.stringify(answer.body), { status: answer.status });
    });
    const confirm = confirmed(false);
    renderAt("/office/pay");
    const close = await form("Uzavřít měsíc");
    const select = close.getByLabelText("Měsíc") as HTMLSelectElement;
    await userEvent.selectOptions(select, select.options[1].value);
    await userEvent.click(close.getByRole("button"));
    expect(confirm).toHaveBeenCalledOnce();
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(close.getByRole("button"));
    expect((await close.findByRole("alert")).textContent).toContain("bez zapsané docházky");
    expect(close.getByRole("listitem").textContent).toContain("15:00, Jana");
    answer = error(409, "rate_not_set", { teachers: [{ teacher_id: "u2", teacher_name: "Petr" }] });
    await userEvent.click(close.getByRole("button"));
    await waitFor(() => expect(close.getByRole("listitem").textContent).toBe("Petr"));
    expect(close.getByRole("alert").textContent).toContain("uzavřete znovu");
  });
});

describe("a parent's rentals", () => {
  it.each([
    ["cs", "Eliška: Housle 3/4, č. V-01", "Kauce vrácena"],
    ["en", "Eliška: Violin 3/4, no. V-01", "Deposit repaid on"],
  ] as ["cs" | "en", string, string][])("are shown in %s", async (language, title, deposit) => {
    fakeApi(me("parent", language), {
      "GET /billing/family/rentals": {
        body: [{ ...rental, returned_on: "2026-10-01", returned_good: true, deposit: "repaid", deposit_repaid_on: "2026-10-02" }],
      },
    });
    renderAt("/family/instruments");
    const row = await card(title);
    expect(row.getByText(new RegExp(deposit))).toBeTruthy();
  });

  it("are named on the invoice", async () => {
    const line = {
      student_name: "Eliška",
      course_name_cs: "Housle 3/4, č. V-01",
      course_name_en: "Violin 3/4, no. V-01",
      lesson_date: null,
      term_price: null,
      lessons_total: null,
      lessons_billable: null,
    };
    const invoice: InvoiceDocument = {
      id: "i1",
      number: "2026-0001",
      family_id: "f1",
      family_name: "Novákovi",
      term_name_cs: "t",
      term_name_en: "t",
      issued_on: "2026-08-18",
      due_on: "2099-09-01",
      total: 2900,
      variable_symbol: "20260001",
      paid: "0.00",
      outstanding: "2900.00",
      state: "unpaid",
      parent_name: "Eva",
      address: "",
      language: "en",
      account_name: "Songthrush",
      account_number: "1/0100",
      lines: [
        { ...line, kind: "rent", amount: 900 },
        { ...line, kind: "deposit", amount: 2000 },
      ],
    };
    fakeApi(me("parent", "en"), { "GET /billing/family/invoices/i1": { body: invoice } });
    renderAt("/family/invoices/i1");
    const document = await screen.findByRole("article", { name: "Invoice 2026-0001" });
    expect(plain(document)).toContain("Eliška: instrument rent, Violin 3/4, no. V-01900 CZK");
    expect(plain(document)).toContain("Eliška: returnable deposit, Violin 3/4, no. V-012,000 CZK");
  });
});
