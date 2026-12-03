/** The coming concerts of a teacher's pupils, or of a family's children. */
import { concerts } from "../../api/concerts";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useLoad } from "../../components/useLoad";
import { useI18n } from "../../i18n";
import { ConcertCard } from "./Program";

export function ProgramPage({ role }: { role: "teacher" | "parent" }) {
  const { t } = useI18n();
  const { data, error } = useLoad(role === "teacher" ? concerts.teaching : concerts.mine);
  return (
    <>
      <h1>{t("concerts.title")}</h1>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data?.length === 0 && <p className="muted">{t("concerts.empty")}</p>}
      {data?.map((concert) => <ConcertCard key={concert.id} concert={concert} />)}
    </>
  );
}
