import { useTranslation } from "react-i18next";
import { useGet } from "../../../api/hooks";
import { ErrorText } from "../../../components/ui";

type Status = { backup: { ok: boolean; last_ok: string | null; error: string | null; overdue: boolean } };
const SERVICES = ["identity", "school", "billing", "messages"] as const;

/** What the office should know about the system itself: backups and work that is stuck. */
export function Home({ name }: { name: string }) {
  const { t, i18n } = useTranslation();
  const status = useGet<Status>("messages", "/system-status");
  const lagging = [
    useGet<string[]>("identity", "/lagging"),
    useGet<string[]>("school", "/lagging"),
    useGet<string[]>("billing", "/lagging"),
    useGet<string[]>("messages", "/lagging"),
  ];
  const stuck = [...new Set(lagging.flatMap((q) => q.data ?? []))];
  const silent = SERVICES.filter((_, i) => lagging[i].isError);
  const backup = status.data?.backup;
  const when = backup?.last_ok && new Date(backup.last_ok).toLocaleString(i18n.language);
  return (
    <>
      <p>{t("common.welcome", { name })}</p>
      {backup && (
        <p className={backup.ok && !backup.overdue ? "muted" : "error"} role={backup.ok && !backup.overdue ? undefined : "alert"}>
          {when ? t("system.lastBackup", { when }) : t("system.noBackup")}
          {!backup.ok && backup.error && ` ${t("system.failed")}`}
          {backup.overdue && when && ` ${t("system.overdue")}`}
        </p>
      )}
      {stuck.length > 0 && <p className="error" role="alert">{t("system.stuck")} {stuck.join(", ")}</p>}
      {silent.length > 0 && <p className="error" role="alert">{t("system.silent")} {silent.join(", ")}</p>}
      <ErrorText error={status.error} />
    </>
  );
}
