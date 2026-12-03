import { useSession } from "../auth/session";
import { useI18n } from "../i18n";
import { ErrorMessage } from "./ErrorMessage";

/** Shown until we know who is signed in. */
export function Pending() {
  const { failed, reload } = useSession();
  const { t } = useI18n();
  if (!failed) return <p className="page">{t("app.loading")}</p>;
  return (
    <div className="page">
      <ErrorMessage error={failed} />
      <button onClick={reload}>{t("app.retry")}</button>
    </div>
  );
}
