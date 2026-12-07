import type { ReactNode } from "react";
import type { Key } from "../i18n";
import { MyChoices } from "./Choices";
import { MyConcerts } from "./Concerts";
import { MyFamily } from "./Family";
import { MyInvoices } from "./Invoices";
import { Apply, MyApplications, Privacy } from "./Joining";
import { MyLessons } from "./Lessons";
import { MyMakeups } from "./Makeups";
import { MyData } from "./MyData";
import { GoOn } from "./Reenrolment";
import { BookSummer, MySummer } from "./Summer";

// Every page a signed-in parent has. The first is the start page.
export const PARENT_PAGES: { path: string; label: Key; element: ReactNode }[] = [
  { path: "", label: "parent.nav.home", element: <MyFamily /> },
  { path: "lessons", label: "parent.nav.lessons", element: <MyLessons /> },
  { path: "makeups", label: "parent.nav.makeups", element: <MyMakeups /> },
  { path: "applications", label: "parent.nav.applications", element: <MyApplications /> },
  { path: "next-term", label: "parent.nav.goon", element: <GoOn /> },
  { path: "messages", label: "parent.nav.choices", element: <MyChoices /> },
  { path: "invoices", label: "parent.nav.invoices", element: <MyInvoices /> },
  { path: "summer-bookings", label: "parent.nav.summer", element: <MySummer /> },
  { path: "concerts", label: "parent.nav.concerts", element: <MyConcerts /> },
  { path: "data", label: "parent.nav.data", element: <MyData /> },
];

// Pages that need no sign-in.
export const PUBLIC_PAGES: { path: string; label: Key; element: ReactNode }[] = [
  { path: "apply", label: "parent.apply.title", element: <Apply /> },
  { path: "summer", label: "parent.summer.title", element: <BookSummer /> },
  { path: "privacy", label: "parent.privacy.title", element: <Privacy /> },
];
