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
  kind: "course" | "discount" | "money_back";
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
  uses: {
    invoice_id: string | null;
    invoice_number: string | null;
    amount: number;
    note: string | null;
    date: string;
  }[];
}

const get = <T>(path: string) => api<T>(`/billing${path}`);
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
  // parent
  mine: () => get<Invoice[]>("/family/invoices"),
  myInvoice: (id: string) => get<InvoiceDocument>(`/family/invoices/${id}`),
  pay: (id: string) => post<{ url: string }>(`/family/invoices/${id}/pay`),
};

/** Leaving the app for the payment provider's page. */
export const provider = { open: (url: string) => window.location.assign(url) };
