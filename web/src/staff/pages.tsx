// Every staff screen: where it is, what the menu calls it and who may open it.
import type { ReactNode } from "react";
import type { Account, Role } from "../api";
import { Accounts } from "../pages/Accounts";
import { Families } from "./Families";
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
  { path: "/families", label: "Rodiny", roles: MANAGERS, element: () => <Families /> },
  { path: "/rooms", label: "Učebny", roles: MANAGERS, element: () => <Rooms /> },
  { path: "/years", label: "Školní rok", roles: MANAGERS, element: () => <SchoolYears /> },
  { path: "/courses", label: "Kurzy a ceník", roles: MANAGERS, element: (me) => <Courses director={me.role === "director"} /> },
  { path: "/teachers", label: "Učitelé", roles: MANAGERS, element: () => <Teachers /> },
  { path: "/my-hours", label: "Moje hodiny", roles: ["teacher"], element: () => <MyHours /> },
  { path: "/accounts", label: "Účty", roles: MANAGERS, element: (me) => <Accounts me={me} /> },
];
