import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { HeldBack } from "../../../components/HeldBack";
import { ErrorText, Section, Table } from "../../../components/ui";

type Application = {
  id: string; child_name: string; course_cs: string; course_en: string; state: string;
  offer: { weekday: number; start: string; teacher: string; starts_on: string } | null;
  trial: { day: string; start: string } | null;
};

export function MyApplications() {
  const { t, i18n } = useTranslation();
  const applications = useGet<Application[]>("school", "/my/applications");
  const answer = useSend(({ id, action }: { id: string; action: "accept" | "decline" }) => api("school", `/offers/${id}/${action}`, { method: "POST" }));
  return (
    <Section title={t("nav.myApplications")}>
      {applications.data?.some((a) => a.state === "offered") && <HeldBack />}
      <Table rows={applications.data} columns={[
        [t("apply.childName"), (a) => a.child_name],
        [t("setup.course"), (a) => (i18n.language === "en" ? a.course_en : a.course_cs)],
        [t("timetable.state"), (a) => (
          <>
            {t(`applicationStates.${a.state}`)}
            {a.trial && a.state === "trial_booked" && <div>{t("applications.trialOn", { when: `${a.trial.day} ${a.trial.start.slice(0, 5)}` })}</div>}
            {a.offer && <div>{t("applications.offered", { when: `${t(`weekdays.${a.offer.weekday}`)} ${a.offer.start.slice(0, 5)}`, teacher: a.offer.teacher })}</div>}
          </>
        )],
        ["", (a) => a.state === "offered" && (
          <span className="row">
            <button type="button" onClick={() => answer.mutate({ id: a.id, action: "accept" })}>{t("applications.accept")}</button>
            <button type="button" className="secondary" onClick={() => window.confirm(t("applications.confirmDecline")) && answer.mutate({ id: a.id, action: "decline" })}>{t("applications.decline")}</button>
          </span>
        )],
      ]} />
      <ErrorText error={answer.error ?? applications.error} />
    </Section>
  );
}
