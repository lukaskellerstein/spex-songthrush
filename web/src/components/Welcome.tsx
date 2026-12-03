import { useSession } from "../auth/session";
import { useI18n, type MessageKey } from "../i18n";

/** The first page of an area; `empty` says that the area has nothing else yet. */
export function Welcome({ title, empty = false }: { title: MessageKey; empty?: boolean }) {
  const { user } = useSession();
  const { t } = useI18n();
  return (
    <>
      <h1>{t(title)}</h1>
      <p>{t("area.welcome", { name: user?.name ?? "" })}</p>
      {empty && <p className="muted">{t("area.empty")}</p>}
    </>
  );
}
