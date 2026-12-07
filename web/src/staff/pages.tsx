// Every staff screen: where it is, what the menu calls it and who may open it.
import type { ReactNode } from "react";
import type { Account, Role } from "../api";
import { Accounts } from "../pages/Accounts";
import { Applications } from "./Applications";
import { Broadcast } from "./Broadcast";
import { Concerts } from "./Concerts";
import { Families } from "./Families";
import { Instruments } from "./Instruments";
import { Invoices } from "./Invoices";
import { MakeupTimes } from "./Makeups";
import { MyLessons } from "./MyLessons";
import { MyStudents } from "./MyStudents";
import { Numbers } from "./Numbers";
import { Pay } from "./Pay";
import { Payments } from "./Payments";
import { Reenrolment } from "./Reenrolment";
import { Summer } from "./Summer";
import { Timetable } from "./Timetable";
import { Courses, Rooms, SchoolYears } from "./Setup";
import { MyHours, Teachers } from "./Teachers";

export interface Page {
  path: string;
  label: string;
  roles: Role[];
  element: (me: Account) => ReactNode;
}

const MANAGERS: Role[] = ["director", "office"];

export const STAFF_PAGES: Page[] = [
  { path: "/numbers", label: "Přehledy", roles: MANAGERS, element: () => <Numbers /> },
  { path: "/pay", label: "Odměny učitelů", roles: MANAGERS, element: (me) => <Pay director={me.role === "director"} /> },
  { path: "/payments", label: "Platby", roles: MANAGERS, element: () => <Payments /> },
  { path: "/invoices", label: "Faktury", roles: MANAGERS, element: () => <Invoices /> },
  { path: "/instruments", label: "Nástroje", roles: MANAGERS, element: () => <Instruments /> },
  { path: "/email", label: "E-mail rodičům", roles: MANAGERS, element: () => <Broadcast /> },
  { path: "/makeups", label: "Náhradní lekce", roles: ["director", "office", "teacher"], element: (me) => <MakeupTimes office={me.role !== "teacher"} /> },
  { path: "/next-term", label: "Další pololetí", roles: MANAGERS, element: () => <Reenrolment /> },
  { path: "/applications", label: "Přihlášky", roles: MANAGERS, element: () => <Applications /> },
  { path: "/timetable", label: "Rozvrh", roles: MANAGERS, element: () => <Timetable /> },
  { path: "/lessons", label: "Moje lekce", roles: ["teacher"], element: () => <MyLessons /> },
  { path: "/my-students", label: "Moji žáci", roles: ["teacher"], element: () => <MyStudents /> },
  { path: "/concerts", label: "Koncerty", roles: MANAGERS, element: () => <Concerts /> },
  { path: "/summer", label: "Letní kurz", roles: MANAGERS, element: (me) => <Summer director={me.role === "director"} /> },
  { path: "/families", label: "Rodiny", roles: MANAGERS, element: () => <Families /> },
  { path: "/rooms", label: "Učebny", roles: MANAGERS, element: () => <Rooms /> },
  { path: "/years", label: "Školní rok", roles: MANAGERS, element: () => <SchoolYears /> },
  { path: "/courses", label: "Kurzy a ceník", roles: MANAGERS, element: (me) => <Courses director={me.role === "director"} /> },
  { path: "/teachers", label: "Učitelé", roles: MANAGERS, element: () => <Teachers /> },
  { path: "/my-hours", label: "Moje hodiny", roles: ["teacher"], element: () => <MyHours /> },
  { path: "/accounts", label: "Účty", roles: MANAGERS, element: (me) => <Accounts me={me} /> },
];
