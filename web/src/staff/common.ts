// Types and lists that several staff screens use. Staff screens are in Czech.
export const DAYS = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"];
export const DAY_OPTIONS = DAYS.map((d, i) => [String(i), d] as [string, string]);

export interface Hours {
  weekday: number;
  start: string;
  end: string;
  building_id?: string;
}
export interface Room {
  id: string;
  name: string;
  capacity: number;
  has_piano: boolean;
  has_grand: boolean;
  is_drum: boolean;
}
export interface Building {
  id: string;
  name: string;
  rooms: Room[];
  hours: Hours[];
}
export interface Year {
  id: string;
  name: string;
  terms: { id: string; number: number; start: string; end: string }[];
  closures: { id: string; name: string; kind: string; start: string; end: string }[];
}
export interface Course {
  id: string;
  kind: "individual" | "group";
  name_cs: string;
  price_group: string;
  minutes: number | null;
  size_limit: number | null;
  min_age: number | null;
  max_age: number | null;
}
export interface Teacher {
  id: string;
  name: string;
  email: string;
  teaches: { course_id: string; building_id: string }[];
  hours: Hours[];
}

export const options = <T extends { id: string }>(items: T[] | undefined, text: (item: T) => string) =>
  (items ?? []).map((i) => [i.id, text(i)] as [string, string]);

export const termOptions = (years: Year[] | undefined) =>
  (years ?? []).flatMap((y) => y.terms.map((t) => [t.id, `${y.name}, ${t.number}. pololetí`] as [string, string]));

export const day = (iso: string) => iso.split("-").reverse().map(Number).join(". ");
