/** What an application says about its trial, offer and place. */
import type { Application, WeeklyPlace } from "../../api/joining";
import { formatDate } from "../../components/format";
import { useI18n } from "../../i18n";
import { useCourseName } from "./fields";

export function useWeeklyTime() {
  const { t } = useI18n();
  const courseName = useCourseName();
  return (place: WeeklyPlace) =>
    t("place.weekly", {
      course: courseName(place.course),
      day: t(`weekday.${place.weekday}`),
      time: place.start,
      minutes: place.minutes,
      teacher: place.teacher_name,
      building: place.building,
      room: place.room,
    });
}

export function Details({ application }: { application: Application }) {
  const { t, language } = useI18n();
  const weekly = useWeeklyTime();
  const { trial, offer, enrolment } = application;
  const date = (iso: string) => formatDate(iso, language);
  return (
    <>
      {trial && (
        <p>
          <strong>{t("place.trial")}:</strong>{" "}
          {t("place.trialAt", {
            date: date(trial.date),
            time: trial.start,
            minutes: trial.minutes,
            teacher: trial.teacher_name,
            building: trial.building,
            room: trial.room,
          })}
        </p>
      )}
      {offer?.status === "open" && (
        <p>
          <strong>{t("place.offer")}:</strong> {weekly(offer)}, {t("place.from", { date: date(offer.start_date) })}
        </p>
      )}
      {offer?.status === "declined" && <p className="muted">{t("place.declined")}</p>}
      {/* With a change ahead, the list of places says which time applies when. */}
      {enrolment?.changing && <p>{t("place.changing")}</p>}
      {enrolment && !enrolment.changing && (
        <p>
          <strong>{t(enrolment.status === "active" ? "place.enrolment" : "place.ended")}:</strong> {weekly(enrolment)},{" "}
          {t("place.from", { date: date(enrolment.start_date) })}
        </p>
      )}
    </>
  );
}
