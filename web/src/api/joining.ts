import { api } from "./client";
import type { Instrument, Weekday } from "./school";

export type Language = "cs" | "en";
export const STATUSES = ["new", "waiting", "offered", "accepted", "closed"] as const;
export type Status = (typeof STATUSES)[number];

export interface CourseBrief {
  id: string;
  name_cs: string;
  name_en: string;
  minutes: number;
}

export interface ApplyOptions {
  instruments: Instrument[];
  courses: (CourseBrief & { min_age: number | null; max_age: number | null })[];
}

export interface Contacts {
  parent_name: string;
  email: string;
  phone: string;
  language: Language;
  address: string;
}

export interface Family extends Contacts {
  id: string;
  name: string;
  status: "active" | "left";
  left_at: string | null;
}

export interface ChildData {
  name: string;
  birth_date: string;
  photo_consent: boolean;
}

export interface Student extends ChildData {
  id: string;
  adult_self: boolean;
}

export interface Wishes {
  instrument: Instrument | null;
  course_id: string | null;
  minutes: number | null;
  days: Weekday[];
  times: string;
  experience: string;
}

export interface NewApplication extends Wishes {
  language: Language;
  parent_name: string;
  email: string;
  phone: string;
  address: string;
  for_self: boolean;
  student_name: string | null;
  birth_date: string;
  photo_consent: boolean;
}

export interface Place {
  teacher_id: string;
  teacher_name: string;
  room_id: string;
  room: string;
  building: string;
}

export interface Trial extends Place {
  id: string;
  date: string;
  start: string;
  minutes: number;
}

export interface WeeklyPlace extends Place {
  id: string;
  course: CourseBrief;
  group_id: string | null;
  weekday: Weekday;
  start: string;
  minutes: number;
  start_date: string;
}

export interface Application {
  id: string;
  status: Status;
  created_at: string;
  family: Family;
  student: Student;
  instrument: Instrument | null;
  course: CourseBrief | null;
  minutes: number | null;
  days: Weekday[];
  times: string;
  experience: string;
  trial: Trial | null;
  offer: (WeeklyPlace & { status: "open" | "accepted" | "declined" | "withdrawn" }) | null;
  /** Of the term now in force. `changing`: the time shown does not apply yet. */
  enrolment: (WeeklyPlace & { status: "active" | "ended"; changing?: boolean }) | null;
}

export interface WeeklySlot extends Place {
  weekday: Weekday;
  start: string;
}

/** A current enrolment of a family, with a change or an end that is ahead. */
export interface EnrolmentPlace extends WeeklyPlace {
  status: "active" | "ended";
  student_id: string;
  student_name: string;
  term: { number: 1 | 2; start: string; end: string };
  /** While a change is ahead: from when the time above applies, and the one until then. */
  from: string | null;
  previous: WeeklySlot | null;
  /** The first day without lessons. */
  end_date: string | null;
}

export interface FamilyDetail {
  family: Family;
  students: Student[];
  applications: Application[];
  enrolments?: EnrolmentPlace[];
}

export interface PlacementChange {
  from: string;
  teacher_id: string;
  room_id: string;
  weekday: Weekday;
  start: string;
}

export interface TrialData {
  date: string;
  start: string;
  minutes: number;
  teacher_id: string;
  room_id: string;
}

export type OfferData = { start_date: string } & (
  | { group_id: string }
  | { course_id: string; teacher_id: string; room_id: string; weekday: Weekday; start: string }
);

export interface GroupSlotData {
  course_id: string;
  term_id: string;
  teacher_id: string;
  room_id: string;
  weekday: Weekday;
  start: string;
}

export interface GroupSlot extends Place {
  id: string;
  course: CourseBrief;
  term: { id: string; number: 1 | 2; year_name: string; start: string; end: string };
  weekday: Weekday;
  start: string;
  minutes: number;
  size_limit: number | null;
  taken: number;
  free: number | null;
  /** While a change is ahead: from when the time shown applies. */
  from?: string | null;
}

export interface WaitingList {
  instrument: Instrument | null;
  course: CourseBrief | null;
  entries: (Application & { first: boolean })[];
  groups: GroupSlot[];
}

const get = <T>(path: string) => api<T>(`/school${path}`);
const post = <T>(path: string, body?: unknown) => api<T>(`/school${path}`, { method: "POST", body });
const put = <T>(path: string, body: unknown) => api<T>(`/school${path}`, { method: "PUT", body });

export const joining = {
  // public
  applyOptions: () => get<ApplyOptions>("/apply/options"),
  apply: (application: NewApplication) => post<void>("/apply", application),
  // parent
  myFamily: () => get<FamilyDetail>("/family"),
  saveContacts: (contacts: Contacts) => put<FamilyDetail>("/family", contacts),
  saveMyChild: (id: string, child: ChildData) => put<Student>(`/family/students/${id}`, child),
  accept: (offerId: string) => post<Application>(`/family/offers/${offerId}/accept`),
  decline: (offerId: string) => post<Application>(`/family/offers/${offerId}/decline`),
  // office
  applications: () => get<Application[]>("/applications"),
  inviteToTrial: (id: string, trial: TrialData) => post<Application>(`/applications/${id}/trial`, trial),
  offer: (id: string, offer: OfferData) => post<Application>(`/applications/${id}/offer`, offer),
  queue: (id: string) => post<Application>(`/applications/${id}/queue`),
  close: (id: string) => post<Application>(`/applications/${id}/close`),
  withdraw: (offerId: string) => post<Application>(`/offers/${offerId}/withdraw`),
  waitingLists: () => get<WaitingList[]>("/waiting-lists"),
  groups: () => get<GroupSlot[]>("/groups"),
  createGroup: (group: GroupSlotData) => post<GroupSlot>("/groups", group),
  deleteGroup: (id: string) => api<void>(`/school/groups/${id}`, { method: "DELETE" }),
  families: (q: string) =>
    get<(Family & { students: string[] })[]>(q ? `/families?q=${encodeURIComponent(q)}` : "/families"),
  family: (id: string) => get<FamilyDetail>(`/families/${id}`),
  addFamily: (family: Contacts & { name: string | null }) => post<FamilyDetail>("/families", family),
  saveFamily: (id: string, family: Contacts & { name: string }) => put<FamilyDetail>(`/families/${id}`, family),
  addChild: (familyId: string, child: ChildData & { adult_self: boolean }) =>
    post<Student>(`/families/${familyId}/students`, child),
  saveChild: (id: string, child: ChildData) => put<Student>(`/students/${id}`, child),
  addApplication: (familyId: string, application: Wishes & { student_id: string }) =>
    post<Application>(`/families/${familyId}/applications`, application),
  changeEnrolment: (id: string, change: PlacementChange) =>
    post<{ from: string }>(`/enrolments/${id}/change`, change),
  endEnrolment: (id: string, from: string) => post<{ end_date: string }>(`/enrolments/${id}/end`, { from }),
  changeGroup: (id: string, change: PlacementChange) => post<{ from: string }>(`/groups/${id}/change`, change),
  markLeft: (id: string) => post<FamilyDetail>(`/families/${id}/left`),
  markReturned: (id: string) => post<FamilyDetail>(`/families/${id}/return`),
};
