import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { HeldBack } from "../../../components/HeldBack";
import { ErrorText, Section, Table } from "../../../components/ui";

type Enrolment = { id: string; student: string; course_cs: string; course_en: string; teacher: string; weekday: number; start: string; state: string; term_id: string };
type Term = { id: string; first_day: string; last_day: string; confirm_by: string | null };

export function Confirmation() {
  const { t, i18n } = useTranslation();
  const enrolments = useGet<Enrolment[]>("school", "/enrolments");
  const terms = useGet<Term[]>("school", "/terms");
  const confirm = useSend((id: string) => api("school", `/enrolments/${id}/confirm`, { method: "POST" }));
  const termOf = (id: string) => terms.data?.find((term) => term.id === id);
  return (
    <Section title={t("nav.confirmation")}>
      <p className="muted">{t("continuation.explain")}</p>
      <HeldBack />
      <Table rows={enrolments.data?.filter((e) => e.state !== "ended")} columns={[
        [t("accounts.name"), (e) => e.student],
        [t("setup.course"), (e) => (i18n.language === "en" ? e.course_en : e.course_cs)],
        [t("timetable.term"), (e) => termOf(e.term_id)?.first_day],
        [t("timetable.when"), (e) => `${t(`weekdays.${e.weekday}`)} ${e.start.slice(0, 5)}, ${e.teacher}`],
        [t("timetable.state"), (e) => t(`enrolmentStates.${e.state}`)],
        ["", (e) => e.state === "awaiting_confirmation" && (
          <>
            {t("continuation.by", { day: termOf(e.term_id)?.confirm_by })}{" "}
            <button type="button" disabled={confirm.isPending} onClick={() => confirm.mutate(e.id)}>{t("continuation.confirm")}</button>
          </>
        )],
      ]} />
      <ErrorText error={confirm.error ?? enrolments.error} />
    </Section>
  );
}
