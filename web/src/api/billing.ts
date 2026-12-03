import { api } from "./client";
import type { Language } from "./joining";

export interface Term {
  term_id: string;
  year_name: string | null;
  number: 1 | 2 | null;
  name_cs: string;
  name_en: string;
  start: string;
  end: string;
  /** Two weeks before the term starts. */
  issue_from: string;
}

export interface Line {
  /** On rent and deposit the course names hold the instrument's. */
  kind: "course" | "discount" | "money_back" | "rent" | "deposit";
  student_name: string;
  course_name_cs: string;
  course_name_en: string;
  lesson_date: string | null;
  term_price: number | null;
  lessons_total: number | null;
  lessons_billable: number | null;
  amount: number;
}

/** Whole crowns are numbers; sums that may hold haléře are strings such as "560.50". */
export interface Invoice {
  id: string;
  number: string;
  family_id: string;
  family_name: string;
  term_name_cs: string;
  term_name_en: string;
  issued_on: string;
  due_on: string;
  total: number;
  variable_symbol: string;
  paid: string;
  outstanding: string;
  state: "paid" | "unpaid";
}

export interface InvoiceDocument extends Invoice {
  parent_name: string;
  address: string;
  /** The family's language. */
  language: Language;
  account_name: string;
  account_number: string;
  /** Empty when the school had none set on the day of issue. */
  school_address?: string;
  school_company_id?: string;
  /** The family's own view only: whether it can be paid by card. */
  card?: boolean;
  lines: Line[];
}

export interface Skipped {
  family_id: string;
  family_name: string | null;
  student_names: string[];
  reason: "price_not_set" | "family_unknown";
}

export interface Preview {
  term: Term;
  families: { family_id: string; family_name: string; total: number; lines: Line[] }[];
  skipped: Skipped[];
}

export interface BankRow {
  id: string;
  date: string;
  amount: string;
  currency: string;
  variable_symbol: string;
  account_name: string;
  message: string;
  state: "unmatched" | "matched" | "assigned" | "aside";
  note: string | null;
  assignable: boolean;
  invoice_id: string | null;
  invoice_number: string | null;
}

export interface Loaded {
  new: number;
  known: number;
  paid: number;
  unmatched: number;
}

export interface Unpaid {
  family_id: string;
  family_name: string;
  parent_name: string;
  email: string;
  phone: string;
  owed: string;
  invoices: { id: string; number: string; due_on: string; total: number; outstanding: string }[];
}

export interface Credit {
  id: string;
  family_id: string;
  family_name: string;
  student_name: string;
  course_name_cs: string;
  course_name_en: string;
  lesson_date: string;
  amount: number;
  remaining: number;
  /** False: no invoice is left to be made for the family, so nothing takes it off. */
  next_invoice: boolean;
  uses: {
    invoice_id: string | null;
    invoice_number: string | null;
    amount: number;
    note: string | null;
    date: string;
  }[];
}

export const KINDS = ["violin", "cello", "flute", "guitar"] as const;
export type Kind = (typeof KINDS)[number];
export const SIZES = ["1/4", "1/2", "3/4", "4/4"] as const;
export type Size = (typeof SIZES)[number];

export interface InstrumentData {
  number: string;
  kind: Kind;
  /** Violins only. */
  size: Size | null;
  condition: string;
  /** Left out: stays as it is (a rented instrument's cannot be set). */
  state?: "available" | "repair" | null;
}

export interface Instrument extends Omit<InstrumentData, "state"> {
  id: string;
  state: "available" | "rented" | "repair";
}

export interface Rentable {
  term_id: string;
  name_cs: string;
  students: { student_id: string; student_name: string; family_name: string | null }[];
}

export type Deposit = "not_billed" | "not_charged" | "unpaid" | "paid" | "to_repay" | "kept" | "repaid";

/** What a family is told about a rental. */
export interface FamilyRental {
  id: string;
  student_name: string;
  instrument_cs: string;
  instrument_en: string;
  term_name_cs: string;
  term_name_en: string;
  rented_on: string;
  returned_on: string | null;
  returned_good: boolean | null;
  deposit: Deposit;
  deposit_repaid_on: string | null;
}

export interface Rental extends FamilyRental {
  instrument_id: string;
  family_id: string;
  family_name: string | null;
  return_note: string | null;
  deposit_repaid_note: string | null;
  /** On no invoice: it can be deleted. */
  deletable: boolean;
}

/** Since when reminders and new blocks are held (after a restore); null: they are not. */
export interface Hold {
  since: string | null;
}

export interface Return {
  good: boolean;
  condition: string;
  repair: boolean;
  returned_on: string;
}

export interface RentalPrices {
  rent: number;
  deposit: number;
}

export interface Rate {
  valid_from: string;
  /** CZK per hour. */
  individual: number;
  group: number;
}

export interface TeacherRates {
  teacher_id: string;
  name: string;
  active: boolean;
  rates: Rate[];
}

export interface ClosedMonth {
  month: string;
  closed_on: string;
  rows: {
    teacher_id: string;
    teacher_name: string;
    individual_minutes: number;
    group_minutes: number;
    pay: number;
  }[];
}

const get = <T>(path: string) => api<T>(`/billing${path}`);
const put = <T>(path: string, body: unknown) => api<T>(`/billing${path}`, { method: "PUT", body });
const post = <T>(path: string, body?: unknown) => api<T>(`/billing${path}`, { method: "POST", body });

export const billing = {
  // office
  terms: () => get<Term[]>("/terms"),
  preview: (termId: string) => get<Preview>(`/invoices/preview?term_id=${termId}`),
  issue: (termId: string) => post<{ issued: Invoice[]; skipped: Skipped[] }>("/invoices/issue", { term_id: termId }),
  invoices: () => get<Invoice[]>("/invoices"),
  invoice: (id: string) => get<InvoiceDocument>(`/invoices/${id}`),
  upload: (file: Blob) =>
    api<Loaded>("/billing/bank/files", { method: "POST", file: { data: file, type: "text/csv" } }),
  rows: () => get<BankRow[]>("/bank/rows"),
  assign: (rowId: string, invoiceId: string) => post<BankRow>(`/bank/rows/${rowId}/assign`, { invoice_id: invoiceId }),
  aside: (rowId: string, note: string) => post<BankRow>(`/bank/rows/${rowId}/aside`, { note }),
  undo: (rowId: string) => post<BankRow>(`/bank/rows/${rowId}/undo`),
  unpaid: () => get<Unpaid[]>("/unpaid"),
  credits: () => get<Credit[]>("/credits"),
  repaid: (creditId: string, note: string) => post<Credit>(`/credits/${creditId}/repaid`, { note: note || null }),
  hold: () => get<Hold>("/hold"),
  clearHold: () => post<Hold>("/hold/clear"),
  // instruments
  instruments: () => get<Instrument[]>("/instruments"),
  addInstrument: (data: InstrumentData) => post<Instrument>("/instruments", data),
  editInstrument: (id: string, data: InstrumentData) => put<Instrument>(`/instruments/${id}`, data),
  rentable: () => get<Rentable[]>("/rentable"),
  rent: (instrumentId: string, studentId: string, termId: string) =>
    post<Rental>(`/instruments/${instrumentId}/rent`, { student_id: studentId, term_id: termId }),
  rentals: () => get<Rental[]>("/rentals"),
  deleteRental: (rentalId: string) => api<void>(`/billing/rentals/${rentalId}`, { method: "DELETE" }),
  takeBack: (rentalId: string, data: Return) => post<Rental>(`/rentals/${rentalId}/return`, data),
  depositRepaid: (rentalId: string, note: string) =>
    post<Rental>(`/rentals/${rentalId}/deposit-repaid`, { note: note || null }),
  // rates, prices (the director changes both) and pay
  rentalPrices: () => get<RentalPrices>("/rental-prices"),
  setRentalPrices: (prices: RentalPrices) => put<RentalPrices>("/rental-prices", prices),
  teacherRates: () => get<TeacherRates[]>("/teacher-rates"),
  setRate: (teacherId: string, rate: Rate) => put<TeacherRates>(`/teachers/${teacherId}/rates`, rate),
  months: () => get<ClosedMonth[]>("/months"),
  closeMonth: (month: string) => post<ClosedMonth>(`/months/${month}/close`),
  /** A plain link: the session cookie goes with it. */
  payFile: (month: string) => `/api/billing/months/${month}/pay.csv`,
  // parent
  myRentals: () => get<FamilyRental[]>("/family/rentals"),
  mine: () => get<Invoice[]>("/family/invoices"),
  myInvoice: (id: string) => get<InvoiceDocument>(`/family/invoices/${id}`),
  pay: (id: string) => post<{ url: string }>(`/family/invoices/${id}/pay`),
};

/** Leaving the app for the payment provider's page. */
export const provider = { open: (url: string) => window.location.assign(url) };
