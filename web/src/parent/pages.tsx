import type { ReactNode } from "react";
import type { Key } from "../i18n";
import { MyFamily } from "./Family";
import { MyLessons } from "./Lessons";

// Every page a signed-in parent has. The first is the start page.
export const PARENT_PAGES: { path: string; label: Key; element: ReactNode }[] = [
  { path: "", label: "parent.nav.home", element: <MyFamily /> },
  { path: "lessons", label: "parent.nav.lessons", element: <MyLessons /> },
];
