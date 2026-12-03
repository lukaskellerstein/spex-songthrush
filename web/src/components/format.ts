/** "út 1. 9. 2026" from "2026-09-01"; the date is a school wall-clock date, not a moment. */
export function formatDate(iso: string, language: "cs" | "en"): string {
  return new Intl.DateTimeFormat(language === "cs" ? "cs-CZ" : "en-GB", {
    weekday: "short",
    day: "numeric",
    month: "numeric",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${iso}T00:00:00Z`));
}
