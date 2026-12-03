import { api } from "./client";
import type { CourseBrief, Place } from "./joining";
import type { Weekday } from "./school";

export type Mark = "attended" | "excused" | "not_excused";
export const MARKS: readonly Mark[] = ["attended", "excused", "not_excused"];
export type CancelBy = "teacher" | "school";

export interface Lesson {
  id: string;
  date: string;
  start: string;
  minutes: number;
  kind: "individual" | "group";
  origin: "regular" | "makeup" | "moved";
  status: "scheduled" | "cancelled";
  cancelled_by: "teacher" | "school" | "parent" | null;
  course: CourseBrief;
  teacher_id: string;
  teacher_name: string;
  room_id: string;
  room: string;
  building_id: string;
  building: string;
  started: boolean;
}

export interface LessonStudent {
  student_id: string;
  name: string;
  phone: string;
  email: string;
  mark: Mark | null;
  note: string;
  marked_by: "parent" | "staff" | null;
}

/** A lesson as the office and its teacher see it. */
export interface StaffLesson extends Lesson {
  locked: boolean;
  students: LessonStudent[];
}

export type ToMove = StaffLesson & { movable: boolean };

/** One child in one lesson, as the parent sees it. */
export interface FamilyLesson extends Lesson {
  student_id: string;
  student_name: string;
  mark: Mark | null;
  note: string;
  can_excuse: boolean;
  excuse_in_time: boolean;
  can_cancel_booking: boolean;
}

export interface OfferedTime {
  makeup_time_id: string;
  date: string;
  start: string;
  minutes: number;
  teacher_name: string;
  room: string;
  building: string;
}

export interface Entitlement {
  lesson_id: string;
  student_id: string;
  student_name: string;
  course: CourseBrief;
  date: string;
  start: string;
  reason: "cancelled" | "excused";
  term_end: string;
  times: OfferedTime[];
}

export interface FamilyLessons {
  blocked: boolean;
  lessons: FamilyLesson[];
  entitlements: Entitlement[];
}

export interface MakeupTime extends Place {
  id: string;
  date: string;
  start: string;
  minutes: number;
  status: "open" | "booked";
  student_name: string | null;
}

export interface TeachingStudent {
  student_id: string;
  name: string;
  phone: string;
  email: string;
  notes: { date: string; note: string }[];
}

export interface Reenrolment extends Place {
  enrolment_id: string;
  student_name: string;
  course: CourseBrief;
  term: { id: string; number: 1 | 2; year_name: string; start: string; end: string };
  deadline: string;
  status: "pending" | "confirmed" | "declined" | "expired";
  weekday: Weekday;
  start: string;
  minutes: number;
}

export interface Round {
  term_id: string;
  deadline: string | null;
  rows: (Reenrolment & { family_id: string; family_name: string; problem: string | null })[];
}

export interface Filters {
  teacher_id?: string;
  building_id?: string;
  room_id?: string;
}

const get = <T>(path: string) => api<T>(`/school${path}`);
const post = <T>(path: string, body?: unknown) => api<T>(`/school${path}`, { method: "POST", body });
const put = <T>(path: string, body: unknown) => api<T>(`/school${path}`, { method: "PUT", body });

export const lessons = {
  // staff
  timetable: (from: string, to: string, filters: Filters = {}) => {
    const query = new URLSearchParams({ from, to });
    for (const [key, value] of Object.entries(filters)) if (value) query.set(key, value);
    return get<StaffLesson[]>(`/lessons?${query}`);
  },
  mark: (id: string, students: { student_id: string; mark: Mark; note: string }[]) =>
    put<StaffLesson>(`/lessons/${id}/marks`, { students }),
  cancel: (id: string, by: CancelBy, note: string) =>
    post<StaffLesson>(`/lessons/${id}/cancel`, { by, note: note || null }),
  cancelRange: (body: { from: string; to: string; by: CancelBy; teacher_id: string | null }) =>
    post<{ cancelled: number; withdrawn: number }>("/cancellations", body),
  toMove: () => get<ToMove[]>("/lessons/to-move"),
  move: (id: string, body: { date: string; start: string; room_id: string }) =>
    post<StaffLesson>(`/lessons/${id}/move`, body),
  // teacher
  students: () => get<TeachingStudent[]>("/teaching/students"),
  makeupTimes: () => get<MakeupTime[]>("/makeup-times"),
  offerTime: (body: { date: string; start: string; minutes: number; room_id: string }) =>
    post<MakeupTime>("/makeup-times", body),
  withdrawTime: (id: string) => api<void>(`/school/makeup-times/${id}`, { method: "DELETE" }),
  // parent
  mine: () => get<FamilyLessons>("/family/lessons"),
  excuse: (lessonId: string, studentId: string) =>
    post<FamilyLesson>(`/family/lessons/${lessonId}/excuse`, { student_id: studentId }),
  book: (lessonId: string, timeId: string) =>
    post<FamilyLesson>("/family/makeups", { lesson_id: lessonId, makeup_time_id: timeId }),
  cancelBooking: (lessonId: string) => post<FamilyLesson>(`/family/makeups/${lessonId}/cancel`),
  myReenrolments: () => get<Reenrolment[]>("/family/reenrolments"),
  answer: (enrolmentId: string, answer: "confirm" | "decline") =>
    post<Reenrolment>(`/family/reenrolments/${enrolmentId}/${answer}`),
  // office re-enrolment
  round: (termId: string) => get<Round>(`/reenrolments/${termId}`),
  openRound: (termId: string, deadline: string) => put<Round>(`/reenrolments/${termId}`, { deadline }),
  decide: (enrolmentId: string, answer: "confirm" | "decline") =>
    post<Reenrolment>(`/reenrolments/${enrolmentId}/${answer}`),
};
