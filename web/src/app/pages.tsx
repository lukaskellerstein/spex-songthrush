import { Accounts } from "../features/auth/Accounts";
import { Prices } from "../features/director/prices/Prices";
import { Buildings, Courses, Families, Teachers, Years } from "../features/office/setup/Setup";
import type { Page, Role } from "./App";

const OFFICE: Role[] = ["office", "director"];

export const pages: Page[] = [
  { path: "/families", label: "nav.families", roles: OFFICE, element: () => <Families /> },
  { path: "/setup/buildings", label: "nav.buildings", roles: OFFICE, element: () => <Buildings /> },
  { path: "/setup/years", label: "nav.years", roles: OFFICE, element: () => <Years /> },
  { path: "/setup/courses", label: "nav.courses", roles: OFFICE, element: () => <Courses /> },
  { path: "/setup/teachers", label: "nav.teachers", roles: OFFICE, element: () => <Teachers /> },
  { path: "/prices", label: "nav.prices", roles: OFFICE, element: (me) => <Prices me={me} /> },
  { path: "/accounts", label: "nav.accounts", roles: OFFICE, element: (me) => <Accounts me={me} /> },
];
