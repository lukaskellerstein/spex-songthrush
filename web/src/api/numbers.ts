import { api } from "./client";
import type { CourseBrief } from "./joining";
import type { Instrument } from "./school";

export interface Numbers {
  terms: { id: string; year: string; number: 1 | 2; start: string; end: string }[];
  term_id: string | null;
  /** The Monday of the week the rooms are shown for. */
  week: string;
  instruments: { instrument: Instrument; students: number; waiting: number }[];
  groups: { course_id: string; name_cs: string; students: number; waiting: number }[];
  rooms: { room_id: string; room: string; building: string; booked_minutes: number; open_minutes: number }[];
  /** `minutes` by month, "YYYY-MM". */
  teachers: { teacher_id: string; name: string; minutes: Record<string, number> }[];
  lessons: { course: CourseBrief; held: number; excused: number; not_excused: number; cancelled: number }[];
}

/** Every unpaid invoice, however old. Amounts are strings: they may hold haléře. */
export interface Owed {
  owed: string;
  invoices: {
    id: string;
    number: string;
    family_name: string;
    due_on: string;
    outstanding: string;
  }[];
}

export const numbers = {
  school: (termId: string, week: string) => {
    const query = new URLSearchParams();
    if (termId) query.set("term_id", termId);
    if (week) query.set("week", week);
    return api<Numbers>(`/school/numbers${query.size ? `?${query}` : ""}`);
  },
  unpaid: () => api<Owed>("/billing/numbers/unpaid"),
};
