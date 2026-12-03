import { api } from "./client";

export type Channel = "email" | "sms";
export type To = "school" | "teacher" | "course" | "instrument";

export interface Named {
  id: string;
  name: string;
}

/** Teachers, courses and instruments (codes) that have current students. */
export interface Targets {
  teachers: Named[];
  courses: Named[];
  instruments: string[];
}

export interface Target {
  to: To;
  target_id: string | null;
  /** With `to: "instrument"` only. */
  instrument?: string | null;
}

export interface Counts {
  /** Families that would get it. */
  recipients: number;
  /** Of them, those who read English. */
  english: number;
  /** Aimed at, but they switched announcements off. */
  opted_out: number;
}

export interface Bulk extends Target {
  /** Chosen here: sending the same id again adds nothing. */
  id: string;
  subject_cs: string;
  body_cs: string;
  subject_en: string | null;
  body_en: string | null;
}

export type MessageKind =
  | "signin_link"
  | "trial_invitation"
  | "place_offer"
  | "invoice"
  | "reminder"
  | "lesson_cancellation"
  | "lesson_moved"
  | "makeup_booking"
  | "announcement";

export interface Logged {
  id: string;
  channel: Channel;
  kind: MessageKind;
  name: string;
  address: string;
  subject: string;
  /** Null for a sign-in link. */
  body: string | null;
  status: "queued" | "sent" | "expired";
  queued_at: string;
  sent_at: string | null;
}

export interface Preferences {
  email: {
    place_offer: boolean;
    lesson_cancellation: boolean;
    makeup_booking: boolean;
    announcement: boolean;
    trial_invitation: boolean;
    lesson_moved: boolean;
  };
  sms: { lesson_cancellation: boolean };
}

const get = <T>(path: string) => api<T>(`/messages${path}`);
const post = <T>(path: string, body: unknown) => api<T>(`/messages${path}`, { method: "POST", body });

export const messages = {
  // office
  targets: () => get<Targets>("/bulk/targets"),
  preview: (target: Target) => post<Counts>("/bulk/preview", target),
  send: (bulk: Bulk) => post<{ recipients: number }>("/bulk", bulk),
  log: (q: string, offset: number) =>
    get<{ items: Logged[]; more: boolean }>(`/log?${new URLSearchParams({ q, offset: String(offset) })}`),
  // parent
  preferences: () => get<Preferences>("/family/preferences"),
  savePreferences: (preferences: Preferences) =>
    api<Preferences>("/messages/family/preferences", { method: "PUT", body: preferences }),
};

/** A random UUID. `crypto.randomUUID` is missing on pages served over plain http by name. */
export function newId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}
