import { Apply } from "../features/apply/Apply";
import { Summer } from "../features/apply/Summer";
import { Summer as OfficeSummer } from "../features/office/summer/Summer";
import { SummerTeaching } from "../features/teacher/summer/SummerTeaching";
import { Accounts } from "../features/auth/Accounts";
import { Applications } from "../features/office/applications/Applications";
import { Concerts } from "../features/office/concerts/Concerts";
import { Overview } from "../features/director/overview/Overview";
import { Months } from "../features/office/months/Months";
import { Instruments } from "../features/office/instruments/Instruments";
import { Leaving } from "../features/office/privacy/Leaving";
import { Privacy } from "../features/parent/privacy/Privacy";
import { Billing } from "../features/office/billing/Billing";
import { Invoices } from "../features/parent/invoices/Invoices";
import { Continuation } from "../features/office/continuation/Continuation";
import { Confirmation } from "../features/parent/confirmation/Confirmation";
import { Messages } from "../features/office/messages/Messages";
import { Preferences } from "../features/parent/preferences/Preferences";
import { Unmarked } from "../features/office/unmarked/Unmarked";
import { MyApplications } from "../features/parent/applications/MyApplications";
import { Makeup } from "../features/parent/makeup/Makeup";
import { Offers } from "../features/teacher/makeup/Offers";
import { Prices } from "../features/director/prices/Prices";
import { Buildings, Courses, Families, Teachers, Years } from "../features/office/setup/Setup";
import { Timetable } from "../features/office/timetable/Timetable";
import { MyLessons as ParentLessons } from "../features/parent/lessons/MyLessons";
import { MyLessons as TeacherLessons } from "../features/teacher/lessons/MyLessons";
import type { Page, Role } from "./App";

const OFFICE: Role[] = ["office", "director"];

export const pages: Page[] = [
  { path: "/apply", label: "nav.apply", roles: [], element: () => <Apply /> },
  { path: "/summer", label: "nav.summer", roles: [], element: (me) => <Summer me={me} /> },
  { path: "/office/summer", label: "nav.summerOffice", roles: OFFICE, element: () => <OfficeSummer /> },
  { path: "/teacher/summer", label: "nav.summerOffice", roles: ["teacher"], element: () => <SummerTeaching /> },
  { path: "/my-applications", label: "nav.myApplications", roles: ["parent"], element: () => <MyApplications /> },
  { path: "/applications", label: "nav.applications", roles: OFFICE, element: () => <Applications /> },
  { path: "/lessons", label: "nav.lessons", roles: ["teacher"], element: () => <TeacherLessons /> },
  { path: "/my-lessons", label: "nav.lessons", roles: ["parent"], element: () => <ParentLessons /> },
  { path: "/unmarked", label: "nav.unmarked", roles: OFFICE, element: () => <Unmarked /> },
  { path: "/makeup-offers", label: "nav.makeupOffers", roles: ["teacher", "office", "director"], element: (me) => <Offers me={me} /> },
  { path: "/makeup", label: "nav.makeup", roles: ["parent"], element: () => <Makeup /> },
  { path: "/my-messages", label: "nav.preferences", roles: ["parent"], element: () => <Preferences /> },
  { path: "/messages", label: "nav.messages", roles: OFFICE, element: () => <Messages /> },
  { path: "/confirmation", label: "nav.confirmation", roles: ["parent"], element: () => <Confirmation /> },
  { path: "/continuation", label: "nav.continuation", roles: OFFICE, element: () => <Continuation /> },
  { path: "/invoices", label: "nav.invoices", roles: ["parent"], element: () => <Invoices /> },
  { path: "/billing", label: "nav.billing", roles: OFFICE, element: () => <Billing /> },
  { path: "/privacy", label: "nav.privacy", roles: ["parent"], element: (me) => <Privacy me={me} /> },
  { path: "/leaving", label: "nav.leaving", roles: OFFICE, element: () => <Leaving /> },
  { path: "/instruments", label: "nav.instruments", roles: OFFICE, element: () => <Instruments /> },
  { path: "/concerts", label: "nav.concerts", roles: OFFICE, element: () => <Concerts /> },
  { path: "/overview", label: "nav.overview", roles: OFFICE, element: () => <Overview /> },
  { path: "/months", label: "nav.months", roles: OFFICE, element: () => <Months /> },
  { path: "/timetable", label: "nav.timetable", roles: OFFICE, element: () => <Timetable /> },
  { path: "/families", label: "nav.families", roles: OFFICE, element: () => <Families /> },
  { path: "/setup/buildings", label: "nav.buildings", roles: OFFICE, element: () => <Buildings /> },
  { path: "/setup/years", label: "nav.years", roles: OFFICE, element: () => <Years /> },
  { path: "/setup/courses", label: "nav.courses", roles: OFFICE, element: () => <Courses /> },
  { path: "/setup/teachers", label: "nav.teachers", roles: OFFICE, element: () => <Teachers /> },
  { path: "/prices", label: "nav.prices", roles: OFFICE, element: (me) => <Prices me={me} /> },
  { path: "/accounts", label: "nav.accounts", roles: OFFICE, element: (me) => <Accounts me={me} /> },
];
