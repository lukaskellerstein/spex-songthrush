import { useSession } from "../auth/session";
import { useI18n, type MessageKey } from "../i18n";

/** The empty first page of an area; later work fills the areas. */
export function Welcome({ title }: { title: MessageKey }) {
  const { user } = useSession();
  const { t } = useI18n();
  return (
    <>
      <h1>{t(title)}</h1>
      <p>{t("area.welcome", { name: user?.name ?? "" })}</p>
      <p className="muted">{t("area.empty")}</p>
    </>
  );
}
