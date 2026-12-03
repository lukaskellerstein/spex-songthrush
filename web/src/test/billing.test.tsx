import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { provider, type BankRow, type Credit, type InvoiceDocument, type Preview } from "../api/billing";
import { formatMoney } from "../components/format";
import { error, fakeApi, me, renderAt, type Call } from "./server";

const changes = (calls: Call[]) => calls.filter((c) => c.method !== "GET");
const form = async (name: string | RegExp) => within(await screen.findByRole("form", { name }));
const card = async (name: string | RegExp) => within(await screen.findByRole("region", { name }));
const confirmed = (answer = true) => {
  const confirm = vi.fn((_question: string) => answer);
  vi.stubGlobal("confirm", confirm);
  return confirm;
};
/** Non-breaking spaces as plain ones, for comparing text. */
const plain = (element: Element) => element.textContent!.replace(/ /g, " ");

const course = {
  student_name: "Eliška",
  course_name_cs: "Housle 45 min",
  course_name_en: "Violin 45 min",
  lesson_date: null,
  term_price: 7800,
  lessons_total: 19,
  lessons_billable: 19,
};
const invoice: InvoiceDocument = {
  id: "i1",
  number: "2026-0001",
  family_id: "f1",
  family_name: "Novákovi",
  term_name_cs: "2026/27, 1. pololetí",
  term_name_en: "2026/27, term 1",
  issued_on: "2026-08-18",
  due_on: "2099-09-01",
  total: 7410,
  variable_symbol: "20260001",
  paid: "0.00",
  outstanding: "7410.00",
  state: "unpaid",
  parent_name: "Eva Nováková",
  address: "Brno",
  language: "en",
  account_name: "Songthrush",
  account_number: "1000000001/0100",
  lines: [
    { ...course, kind: "course", amount: 7800 },
    { ...course, kind: "money_back", lesson_date: "2026-06-01", amount: -390 },
  ],
};

describe("money", () => {
  it("is written without rounding", () => {
    expect(formatMoney(15560, "cs")).toBe("15 560 Kč");
    expect(formatMoney("1234567.50", "cs")).toBe("1 234 567,50 Kč");
    expect(formatMoney("560.00", "en")).toBe("560 CZK");
    expect(formatMoney(-390, "en")).toBe("−390 CZK");
  });
});

describe("a parent's invoices", () => {
  const routes = {
    "GET /billing/family/invoices": { body: [invoice] },
    "GET /billing/family/invoices/i1": { body: invoice },
    "POST /billing/family/invoices/i1/pay": { body: { url: "/api/billing/fakecard/p1" } },
  };

  it("lists them in the chosen language", async () => {
    fakeApi(me("parent", "cs"), routes);
    renderAt("/family/invoices");
    const row = await card("Faktura 2026-0001");
    expect(row.getByText("Neuhrazeno")).toBeTruthy();
    expect(row.getByRole("link").getAttribute("href")).toBe("/family/invoices/i1");
  });

  it("shows the document in the family's language, without VAT or QR, and pays it by card", async () => {
    // The screen is switched to Czech; the family's own language is English.
    localStorage.setItem("st_language", "cs");
    const calls = fakeApi(me("parent", "en"), routes);
    const open = vi.spyOn(provider, "open").mockImplementation(() => {});
    renderAt("/family/invoices/i1");
    const document = await screen.findByRole("article", { name: "Invoice 2026-0001" });
    const text = plain(document);
    for (const part of [
      "Eliška: Violin 45 min",
      "money back for the lesson of",
      "−390 CZK",
      "7,410 CZK",
      "1000000001/0100",
      "Variable symbol20260001",
      "Billed to: Novákovi, Eva Nováková, Brno",
    ])
      expect(text).toContain(part);
    expect(text).not.toMatch(/VAT|DPH|QR/);
    expect(document.querySelector("img, canvas, svg")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /Zaplatit kartou/ }));
    await waitFor(() => expect(open).toHaveBeenCalledWith("/api/billing/fakecard/p1"));
    expect(changes(calls)).toHaveLength(1);
    open.mockRestore();
  });

  it("says why it cannot be paid, and offers no payment once it is paid", async () => {
    let shown = invoice;
    fakeApi(me("parent", "en"), {
      "GET /billing/family/invoices/i1": () => ({ body: shown }),
      "POST /billing/family/invoices/i1/pay": () => {
        shown = { ...invoice, state: "paid", paid: "7410.00", outstanding: "0.00" };
        return error(409, "invoice_paid");
      },
    });
    renderAt("/family/invoices/i1");
    await userEvent.click(await screen.findByRole("button", { name: /by card/ }));
    expect((await screen.findByRole("alert")).textContent).toBe("The invoice is already paid.");
    expect(await screen.findByText("Paid")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /by card/ })).toBeNull();
  });
});

describe("the office's invoices", () => {
  const term = {
    term_id: "t1",
    year_name: "2026/27",
    number: 1 as const,
    name_cs: "2026/27, 1. pololetí",
    name_en: "2026/27, term 1",
    start: "2026-09-01",
    end: "2027-01-31",
    issue_from: "2026-08-18",
  };
  const preview: Preview = {
    term,
    families: [{ family_id: "f1", family_name: "Novákovi", total: 7410, lines: invoice.lines }],
    skipped: [{ family_id: "f2", family_name: null, student_names: ["Jan"], reason: "price_not_set" }],
  };

  it("previews a term and asks before issuing", async () => {
    let list: InvoiceDocument[] = [];
    const calls = fakeApi(me("office"), {
      "GET /billing/terms": { body: [term] },
      "GET /billing/invoices": () => ({ body: list }),
      "GET /billing/invoices/preview?term_id=t1": { body: preview },
      "POST /billing/invoices/issue": () => {
        list = [invoice];
        return { body: { issued: [invoice], skipped: [] } };
      },
    });
    const confirm = confirmed(false);
    renderAt("/office/invoices");
    await screen.findByRole("option", { name: term.name_cs });
    await userEvent.selectOptions(screen.getByLabelText("Pololetí k fakturaci"), "t1");
    expect(screen.getByText(/dva týdny před začátkem pololetí: út 18/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Zobrazit náhled" }));
    const family = await card("Novákovi");
    expect(family.getByText(/vrácení za lekci/)).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain("Jan): kurz nemá nastavenou cenu");
    const issue = screen.getByRole("button", { name: "Vystavit faktury (1)" });
    await userEvent.click(issue);
    expect(confirm).toHaveBeenCalledOnce();
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(issue);
    expect((await screen.findByRole("status")).textContent).toBe("Vystaveno faktur: 1");
    expect(changes(calls)[0].body).toEqual({ term_id: "t1" });
    expect((await screen.findByRole("link", { name: "2026-0001" })).getAttribute("href")).toBe("/office/invoices/i1");
  });

  it("opens a document in Czech", async () => {
    fakeApi(me("office"), { "GET /billing/invoices/i1": { body: invoice } });
    renderAt("/office/invoices/i1");
    const document = await screen.findByRole("article", { name: "Faktura 2026-0001" });
    expect(plain(document)).toContain("Eliška: Housle 45 min");
    expect(plain(document)).not.toMatch(/DPH|VAT|QR/);
  });

  it("shows what was received beyond the total, in the list and on the document", async () => {
    const over: InvoiceDocument = { ...invoice, state: "paid", paid: "7410.10", outstanding: "0.00" };
    fakeApi(me("office"), {
      "GET /billing/terms": { body: [] },
      "GET /billing/invoices": { body: [over] },
      "GET /billing/invoices/i1": { body: over },
    });
    renderAt("/office/invoices");
    const row = (await screen.findByRole("link", { name: "2026-0001" })).closest("tr")!;
    expect(plain(row)).toContain("Zaplaceno — přeplaceno o 0,10 Kč");
    await userEvent.click(screen.getByRole("link", { name: "2026-0001" }));
    const document = await screen.findByRole("article", { name: "Faktura 2026-0001" });
    expect(plain(document)).toContain("přeplaceno o 0,10 Kč");
  });

  it("tells a parent of an overpayment in the family's language", async () => {
    const over: InvoiceDocument = { ...invoice, state: "paid", paid: "14820.00", outstanding: "0.00" };
    fakeApi(me("parent", "en"), { "GET /billing/family/invoices/i1": { body: over } });
    renderAt("/family/invoices/i1");
    const document = await screen.findByRole("article", { name: "Invoice 2026-0001" });
    expect(plain(document)).toContain("Paid — overpaid by 7,410 CZK");
  });
});

const row: BankRow = {
  id: "r1",
  date: "2026-09-04",
  amount: "5400.00",
  currency: "CZK",
  variable_symbol: "",
  account_name: "Petr Dvorak",
  message: "skola hudby",
  state: "unmatched",
  note: null,
  assignable: true,
  invoice_id: null,
  invoice_number: null,
};

describe("the bank statement", () => {
  it("loads a file as it is and says what came of it, or which line is wrong", async () => {
    let answer: object = { body: { new: 2, known: 0, paid: 1, unmatched: 1 } };
    const calls = fakeApi(me("office"), {
      "GET /billing/hold": { body: { since: null } },
      "GET /billing/bank/rows": { body: [] },
      "GET /billing/invoices": { body: [] },
      "POST /billing/bank/files": () => answer,
    });
    renderAt("/office/bank");
    const upload = await form("Nahrát výpis");
    const file = new File(["date;amount"], "vypis.csv", { type: "text/csv" });
    await userEvent.upload(upload.getByLabelText("Soubor s výpisem (CSV)"), file);
    await userEvent.click(upload.getByRole("button", { name: "Nahrát výpis" }));
    expect((await upload.findByRole("status")).textContent).toContain("zaplacené faktury: 1, nespárované: 1");
    expect(changes(calls)[0].body).toBe(file);
    expect(changes(calls)[0].headers["Content-Type"]).toBe("text/csv");
    answer = error(422, "bank_file_invalid", { line: 3 });
    await userEvent.click(upload.getByRole("button", { name: "Nahrát výpis" }));
    expect((await upload.findByRole("alert")).textContent).toContain("na řádku 3");
  });

  it("assigns a row to an unpaid invoice or sets it aside with a note", async () => {
    const calls = fakeApi(me("office"), {
      "GET /billing/hold": { body: { since: null } },
      "GET /billing/bank/rows": { body: [row] },
      "GET /billing/invoices": { body: [invoice, { ...invoice, id: "i2", number: "2026-0002", state: "paid" }] },
      "POST /billing/bank/rows/r1/assign": { body: row },
      "POST /billing/bank/rows/r1/aside": error(409, "bank_row_state"),
    });
    renderAt("/office/bank");
    const assign = await form("Přiřadit k faktuře");
    await assign.findByRole("option", { name: /2026-0001/ });
    expect(assign.queryByRole("option", { name: /2026-0002/ })).toBeNull();
    await userEvent.selectOptions(assign.getByLabelText("Faktura"), "i1");
    await userEvent.click(assign.getByRole("button", { name: "Přiřadit k faktuře" }));
    await waitFor(() => expect(changes(calls)[0].body).toEqual({ invoice_id: "i1" }));
    const aside = await form("Odložit stranou");
    await userEvent.type(aside.getByLabelText("Poznámka"), "dar");
    await userEvent.click(aside.getByRole("button", { name: "Odložit stranou" }));
    expect((await screen.findByRole("alert")).textContent).toContain("mezitím");
    expect(changes(calls)[1].body).toEqual({ note: "dar" });
  });

  it("asks before undoing", async () => {
    const calls = fakeApi(me("office"), {
      "GET /billing/hold": { body: { since: null } },
      "GET /billing/bank/rows": {
        body: [{ ...row, state: "assigned", invoice_id: "i1", invoice_number: "2026-0001" }],
      },
      "GET /billing/invoices": { body: [] },
      "POST /billing/bank/rows/r1/undo": { body: row },
    });
    const confirm = confirmed(false);
    renderAt("/office/bank");
    const undo = await screen.findByRole("button", { name: "Vrátit zpět" });
    await userEvent.click(undo);
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(undo);
    await waitFor(() => expect(changes(calls)).toHaveLength(1));
  });
});

describe("unpaid and money back", () => {
  it("lists who owes how much", async () => {
    fakeApi(me("office"), {
      "GET /billing/hold": { body: { since: null } },
      "GET /billing/unpaid": {
        body: [
          {
            family_id: "f1",
            family_name: "Novákovi",
            parent_name: "Eva",
            email: "eva@x.test",
            phone: "111",
            owed: "7410.50",
            invoices: [{ id: "i1", number: "2026-0001", due_on: "2026-09-01", total: 7411, outstanding: "7410.50" }],
          },
        ],
      },
    });
    renderAt("/office/unpaid");
    const family = await screen.findByRole("region", { name: "Novákovi" });
    expect(plain(family)).toContain("Dluží 7 410,50 Kč");
  });

  it("asks before recording money as repaid", async () => {
    const credit: Credit = {
      next_invoice: true,
      id: "c1",
      family_id: "f1",
      family_name: "Novákovi",
      student_name: "Eliška",
      course_name_cs: "Housle 45 min",
      course_name_en: "Violin 45 min",
      lesson_date: "2026-10-05",
      amount: 390,
      remaining: 390,
      uses: [],
    };
    const calls = fakeApi(me("office"), {
      "GET /billing/credits": { body: [credit] },
      "POST /billing/credits/c1/repaid": error(409, "credit_used"),
    });
    const confirm = confirmed(false);
    renderAt("/office/money-back");
    const repay = await form("Zaznamenat vrácení převodem");
    await userEvent.type(repay.getByLabelText("Poznámka k převodu"), "účet 12");
    await userEvent.click(repay.getByRole("button"));
    expect(changes(calls)).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(repay.getByRole("button"));
    expect((await screen.findByRole("alert")).textContent).toContain("vypořádaná");
    expect(changes(calls)[0].body).toEqual({ note: "účet 12" });
  });
});
