export type Line = { kind: string; amount: number; enrolment_id?: string; student?: string; course_cs?: string; course_en?: string; instrument?: string; lessons?: number; of?: number; discounted?: boolean };

export type Invoice = {
  id: string;
  number: string;
  family_id: string;
  family: string;
  issued_on: string;
  due_on: string;
  total: number;
  owed: string;
  card_failed_at: string | null;
  state: "issued" | "paid";
  variable_symbol: string;
  lines: Line[];
  credit_notes: { number: string; amount: number; reason: string }[];
};
