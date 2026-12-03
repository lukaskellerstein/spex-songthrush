import { school } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useLoad } from "../../components/useLoad";
import { useI18n } from "../../i18n";
import { AvailabilityForm } from "./AvailabilityForm";

/** The signed-in teacher's own availability. */
export function MyAvailabilityPage() {
  const { t } = useI18n();
  const me = useLoad(school.me);
  const buildings = useLoad(school.buildings);
  const error = me.error ?? buildings.error;
  return (
    <>
      <h1>{t("availability.mine")}</h1>
      <ErrorMessage error={error} />
      {(me.data === null || buildings.data === null) && !error && <p>{t("app.loading")}</p>}
      {me.data && buildings.data && (
        <>
          <p>
            {t("teachers.instruments")}:{" "}
            {me.data.instruments.map((i) => t(`instrument.${i}`)).join(", ") || t("teachers.noInstruments")}
          </p>
          <p className="muted">{t("availability.hint")}</p>
          <AvailabilityForm teacher={me.data} buildings={buildings.data} onSaved={me.reload} />
        </>
      )}
    </>
  );
}
