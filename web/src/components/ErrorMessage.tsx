import { ApiError } from "../api/client";
import { dictionaries, useI18n, type MessageKey } from "../i18n";

/** A server error in plain words. */
export function ErrorMessage({ error }: { error: ApiError | null }) {
  const { language, t } = useI18n();
  if (!error) return null;
  const key = `error.${error.code}`;
  const known = key in dictionaries[language];
  return (
    <p role="alert" className="error">
      {t(known ? (key as MessageKey) : "error.unknown", error.params)}
    </p>
  );
}
