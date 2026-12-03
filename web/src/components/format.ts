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

/** The date on the school's wall clock of a moment such as "2026-09-01T22:30:00Z". */
export function formatMomentDate(moment: string, language: "cs" | "en"): string {
  // en-CA writes YYYY-MM-DD.
  return formatDate(new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Prague" }).format(new Date(moment)), language);
}

/** "út 1. 9. 2026 14:05" on the school's wall clock. */
export function formatMoment(moment: string, language: "cs" | "en"): string {
  const time = new Intl.DateTimeFormat("cs-CZ", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Europe/Prague",
  }).format(new Date(moment));
  return `${formatMomentDate(moment, language)} ${time}`;
}

/**
 * "7 800 Kč" or "7,699.50 CZK" from whole crowns (7800) or an exact amount ("7699.50"),
 * without ever turning it into a floating-point number.
 */
export function formatMoney(amount: number | string, language: "cs" | "en"): string {
  const [whole, cents = ""] = String(amount).split(".");
  const sign = whole.startsWith("-") ? "−" : "";
  const grouped = whole.replace("-", "").replace(/\B(?=(\d{3})+$)/g, language === "cs" ? "\u00a0" : ",");
  const fraction = /[1-9]/.test(cents) ? `${language === "cs" ? "," : "."}${cents}` : "";
  return `${sign}${grouped}${fraction}\u00a0${language === "cs" ? "Kč" : "CZK"}`;
}

/** Today on the school's wall clock, as "YYYY-MM-DD". */
export function today(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Prague" }).format(new Date());
}

/** "YYYY-MM-DD" moved by whole days. */
export function addDays(iso: string, days: number): string {
  const day = new Date(`${iso}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + days);
  return day.toISOString().slice(0, 10);
}

export function mondayOf(iso: string): string {
  return addDays(iso, -((new Date(`${iso}T00:00:00Z`).getUTCDay() + 6) % 7));
}
