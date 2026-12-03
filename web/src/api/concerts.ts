import { api } from "./client";
import type { StaffLesson } from "./lessons";

export interface Entry {
  student_name: string;
  piece: string;
  teacher_name: string;
  /** For the office only. */
  photo_consent?: boolean;
  /** For the office only: what the edit form is filled with. */
  student_id?: string;
  teacher_id?: string;
  /** For a parent: a child of their own. */
  own?: boolean;
}

export interface Concert {
  id: string;
  date: string;
  start: string;
  minutes: number;
  room: string;
  building: string;
  title: string;
  status: "planned" | "cancelled";
  items: Entry[];
}

/** A lesson a concert cancels, with the names of who attends it. */
export type ClashingLesson = Omit<StaffLesson, "students" | "locked"> & { students: string[] };

export interface OfficeConcert extends Concert {
  started: boolean;
  cancelled_lessons: ClashingLesson[];
}

export interface Options {
  halls: { id: string; name: string; building: string }[];
  teachers: { id: string; name: string }[];
  students: {
    id: string;
    name: string;
    family_name: string;
    photo_consent: boolean;
    teacher_ids: string[];
  }[];
}

export interface PlanBody {
  date: string;
  start: string;
  minutes: number;
  room_id: string;
  items: { student_id: string; piece: string; teacher_id: string }[];
}

export interface Preview {
  lessons: ClashingLesson[];
  makeup_times: { id: string; start: string; minutes: number; teacher_name: string; room: string }[];
}

const get = <T>(path: string) => api<T>(`/school${path}`);
const post = <T>(path: string, body?: unknown) => api<T>(`/school${path}`, { method: "POST", body });

export const concerts = {
  // office
  options: () => get<Options>("/concerts/options"),
  all: () => get<OfficeConcert[]>("/concerts"),
  preview: (body: PlanBody) => post<Preview>("/concerts/preview", body),
  plan: (body: PlanBody & { title: string; cancel_lesson_ids: string[] }) =>
    post<OfficeConcert>("/concerts", body),
  cancel: (id: string) => post<OfficeConcert>(`/concerts/${id}/cancel`),
  previewEdit: (id: string, items: PlanBody["items"]) => post<Preview>(`/concerts/${id}/preview`, { items }),
  edit: (id: string, body: { title: string; items: PlanBody["items"]; cancel_lesson_ids: string[] }) =>
    api<OfficeConcert>(`/school/concerts/${id}`, { method: "PUT", body }),
  // teacher and parent
  teaching: () => get<Concert[]>("/concerts"),
  mine: () => get<Concert[]>("/family/concerts"),
};
