// A lesson as the school service returns it.
export interface Lesson {
  id: string;
  date: string;
  start: string;
  end: string;
  minutes: number;
  kind: "regular" | "makeup" | "trial";
  status: "planned" | "cancelled_teacher" | "cancelled_school";
  course_cs: string;
  course_en: string;
  course_kind: "individual" | "group";
  teacher_id: string;
  teacher: string;
  room: string;
  room_id: string;
  building: string;
  students: { student_id: string; name: string; mark: string | null; note: string; excused_at: string | null }[];
}

export const KIND_CS = { regular: "", makeup: "náhradní", trial: "zkušební" };
export const STATUS_CS = { planned: "", cancelled_teacher: "zrušil učitel", cancelled_school: "zrušila škola" };
