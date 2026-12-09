export function day(iso: string, language: string) {
  return new Date(`${iso}T12:00:00`).toLocaleDateString(language === "en" ? "en-GB" : "cs-CZ", { day: "numeric", month: "long", year: "numeric" });
}
