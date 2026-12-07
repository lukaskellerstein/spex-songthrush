import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Form, Section, Table, type Values } from "../../../components/ui";
import type { Invoice } from "../billing/types";

type Enrolment = { id: string; family_id: string; student: string; course_cs: string; teacher: string; weekday: number; start: string; state: string };
type Term = { id: string; first_day: string; last_day: string; confirm_by: string | null };
type Opened = { offered: number; skipped: { student: string; reason: string }[] };

export function Continuation() {
  const { t } = useTranslation();
  const [termId, setTermId] = useState("");
  const terms = useGet<Term[]>("school", "/terms");
  const enrolments = useGet<Enrolment[]>("school", `/enrolments?term_id=${termId}`, termId !== "");
  const unpaid = useGet<Invoice[]>("billing", "/unpaid");
  const open = useSend((v: Values) => api<Opened>("school", `/terms/${termId}/confirmation`, { body: v }));
  const leave = useSend((id: string) => api("school", `/enrolments/${id}/leave`, { method: "POST" }));
  const confirm = useSend((id: string) => api("school", `/enrolments/${id}/confirm`, { method: "POST" }));
  const term = terms.data?.find((x) => x.id === termId);
  return (
    <>
      <Section title={t("nav.continuation")}>
        <label>
          {t("timetable.term")}
          <select name="term" value={termId} onChange={(e) => { setTermId(e.target.value); open.reset(); }}>
            <option value="">—</option>
            {terms.data?.map((x) => <option key={x.id} value={x.id}>{x.first_day} – {x.last_day}</option>)}
          </select>
        </label>
        {term?.confirm_by && <p>{t("continuation.by", { day: term.confirm_by })}</p>}
        {termId && (
          <Form key={termId} fields={[{ name: "confirm_by", label: t("continuation.confirmBy"), type: "date" }]} submit={t("continuation.open")} onSubmit={(v) => open.mutate(v)} error={open.error} pending={open.isPending} />
        )}
        {open.data && (
          <div role="status">
            <p>{t("continuation.offered", { count: open.data.offered })}</p>
            <ul>{open.data.skipped.map((s) => <li key={s.student}>{s.student}: {t(`errors.${s.reason}`)}</li>)}</ul>
          </div>
        )}
      </Section>
      {termId && (
        <Section title={t("continuation.enrolled")}>
          <Table rows={enrolments.data} columns={[
            [t("accounts.name"), (e) => e.student],
            [t("setup.course"), (e) => e.course_cs],
            [t("timetable.when"), (e) => `${t(`weekdays.${e.weekday}`)} ${e.start.slice(0, 5)}, ${e.teacher}`],
            [t("timetable.state"), (e) => t(`enrolmentStates.${e.state}`)],
            [t("continuation.unpaid"), (e) => unpaid.data?.filter((i) => i.family_id === e.family_id).map((i) => (
              <div key={i.id} className="error">{`${i.number}: ${i.owed} Kč, ${t("billing.due")} ${i.due_on}`}</div>
            ))],
            ["", (e) => (e.state === "active" || e.state === "awaiting_confirmation") && (
              <>
                {e.state === "awaiting_confirmation" && <button type="button" className="link" onClick={() => confirm.mutate(e.id)}>{t("continuation.confirm")}</button>}{" "}
                <button type="button" className="link" onClick={() => window.confirm(t("continuation.reallyLeave", { name: e.student })) && leave.mutate(e.id)}>{t("continuation.leave")}</button>
              </>
            )],
          ]} />
          <ErrorText error={leave.error ?? confirm.error} />
          <ErrorText error={unpaid.error} />
        </Section>
      )}
    </>
  );
}
