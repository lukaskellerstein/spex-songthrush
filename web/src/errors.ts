import { ApiError } from "./api";
import type { Key } from "./i18n";
import cs from "./locales/cs.json";

export function errorKey(error: unknown): Key {
  const key = `staff.error.${error instanceof ApiError ? error.code : "unknown"}`;
  return key in cs ? (key as Key) : "staff.error.unknown";
}
