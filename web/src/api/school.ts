import { api } from "./client";

export const INSTRUMENTS = ["piano", "violin", "cello", "guitar", "flute", "drums", "singing"] as const;
export type Instrument = (typeof INSTRUMENTS)[number];
export const LENGTHS = ["30", "45", "60"] as const;
export type Length = (typeof LENGTHS)[number];
/** 0 is Monday, as the API counts. */
export const WEEKDAYS = [0, 1, 2, 3, 4, 5, 6] as const;
export type Weekday = (typeof WEEKDAYS)[number];
export const EQUIPMENT = ["piano", "grand_piano", "drum_kit", "hall"] as const;

export interface DateRange {
  start: string;
  end: string;
}

export interface Term extends DateRange {
  id: string;
  number: 1 | 2;
  teaching_dates: string[];
  holidays: string[];
}

export interface Break extends DateRange {
  id: string;
  name: string;
}

export interface Year {
  id: string;
  name: string;
  terms: Term[];
  breaks: Break[];
}

export interface Hours {
  weekday: Weekday;
  opens: string;
  closes: string;
}

export interface RoomData {
  name: string;
  capacity: number;
  piano: boolean;
  grand_piano: boolean;
  drum_kit: boolean;
  hall: boolean;
}

export interface Room extends RoomData {
  id: string;
  building_id: string;
}

export interface Building {
  id: string;
  name: string;
  hours: Hours[];
  rooms: Room[];
}

export interface GroupData {
  name_cs: string;
  name_en: string;
  minutes: number;
  size_limit: number | null;
  min_age: number | null;
  max_age: number | null;
}

export interface Course extends GroupData {
  id: string;
  kind: "individual" | "group";
  instrument: Instrument | null;
}

export interface Prices {
  individual: Record<Length, number | null>;
  groups: Record<string, number | null>;
}

export interface Slot {
  building_id: string;
  weekday: Weekday;
  from: string;
  to: string;
}

export interface Teacher {
  id: string;
  name: string;
  email: string;
  active: boolean;
  instruments: Instrument[];
  availability: (Slot & { outside_hours: boolean })[];
}

const get = <T>(path: string) => api<T>(`/school${path}`);
const post = <T>(path: string, body?: unknown) => api<T>(`/school${path}`, { method: "POST", body });
const put = <T>(path: string, body: unknown) => api<T>(`/school${path}`, { method: "PUT", body });

export const school = {
  years: () => get<Year[]>("/years"),
  createYear: (year: { name: string; terms: DateRange[] }) => post<Year>("/years", year),
  updateYear: (id: string, year: { name: string; terms: DateRange[] }) => put<Year>(`/years/${id}`, year),
  addBreak: (yearId: string, data: DateRange & { name: string }) => post<Year>(`/years/${yearId}/breaks`, data),
  deleteBreak: (yearId: string, breakId: string) =>
    api<void>(`/school/years/${yearId}/breaks/${breakId}`, { method: "DELETE" }),
  buildings: () => get<Building[]>("/buildings"),
  createBuilding: (name: string) => post<Building>("/buildings", { name }),
  updateBuilding: (id: string, data: { name: string; hours: Hours[] }) => put<Building>(`/buildings/${id}`, data),
  createRoom: (buildingId: string, room: RoomData) => post<Room>(`/buildings/${buildingId}/rooms`, room),
  updateRoom: (id: string, room: RoomData) => put<Room>(`/rooms/${id}`, room),
  courses: () => get<Course[]>("/courses"),
  updateCourse: (id: string, data: GroupData) => put<Course>(`/courses/${id}`, data),
  prices: (yearId: string) => get<Prices>(`/years/${yearId}/prices`),
  setPrices: (yearId: string, prices: Prices) => put<Prices>(`/years/${yearId}/prices`, prices),
  copyPrices: (yearId: string) => post<Prices>(`/years/${yearId}/prices/copy`),
  teachers: () => get<Teacher[]>("/teachers"),
  me: () => get<Teacher>("/teachers/me"),
  setInstruments: (id: string, instruments: Instrument[]) =>
    put<Teacher>(`/teachers/${id}/instruments`, { instruments }),
  setAvailability: (id: string, availability: Slot[]) =>
    put<Teacher>(`/teachers/${id}/availability`, { availability }),
};
