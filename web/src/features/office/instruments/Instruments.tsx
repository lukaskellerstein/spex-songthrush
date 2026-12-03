import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Form, Section, Table, type Values } from "../../../components/ui";

type Instrument = { id: string; number: string; type: string; size: string; condition: string; state: string };
type Rental = { id: string; number: string; type: string; student: string; from_day: string; returned_on: string | null; return_condition: string | null; deposit_to_repay: number; deposit_repaid_on: string | null };

export function Instruments() {
  const { t } = useTranslation();
  const instruments = useGet<Instrument[]>("billing", "/instruments");
  const students = useGet<{ id: string; name: string }[]>("billing", "/students");
  const rentals = useGet<Rental[]>("billing", "/rentals");
  const [round, setRound] = useState(0);
  const done = () => setRound((n) => n + 1);
  const add = useSend((v: Values) => api("billing", "/instruments", { body: v }), done);
  const rent = useSend((v: Values) => api("billing", "/rentals", { body: v }), done);
  const change = useSend(({ id, state }: { id: string; state: string }) => api("billing", `/instruments/${id}`, { method: "PATCH", body: { state } }));
  const back = useSend(({ id, condition }: { id: string; condition: string }) =>
    api("billing", `/rentals/${id}/return`, { body: { condition, returned_on: new Date().toLocaleDateString("sv-SE") } }),
  );
  const repaid = useSend((id: string) => api("billing", `/rentals/${id}/deposit-repaid`, { method: "POST" }));
  const free = instruments.data?.filter((i) => i.state === "available");
  return (
    <>
      <Section title={t("instruments.list")}>
        <Table rows={instruments.data} columns={[
          [t("instruments.number"), (i) => i.number],
          [t("instruments.type"), (i) => `${i.type} ${i.size}`],
          [t("instruments.condition"), (i) => i.condition],
          [t("timetable.state"), (i) => t(`instrumentStates.${i.state}`)],
          ["", (i) => i.state !== "rented" && (
            <>
              {["available", "repair", "retired"].filter((s) => s !== i.state).map((state) => <button type="button" className="link" key={state} onClick={() => change.mutate({ id: i.id, state })}>{t(`instruments.set_${state}`)}</button>)}
            </>
          )],
        ]} />
        <ErrorText error={change.error ?? instruments.error} />
        <Form key={round} fields={[
          { name: "number", label: t("instruments.number") },
          { name: "type", label: t("instruments.type") },
          { name: "size", label: t("instruments.size"), required: false },
          { name: "condition", label: t("instruments.condition"), required: false },
        ]} submit={t("instruments.add")} onSubmit={(v) => add.mutate(v)} error={add.error} />
      </Section>
      <Section title={t("instruments.rent")}>
        <Form key={round} fields={[
          { name: "instrument_id", label: t("instruments.instrument"), type: "select", options: free?.map((i) => [i.id, `${i.number} ${i.type} ${i.size}`]) },
          { name: "student_id", label: t("timetable.student"), type: "select", options: students.data?.map((s) => [s.id, s.name]) },
          { name: "from_day", label: t("instruments.from"), type: "date" },
        ]} submit={t("instruments.rentIt")} onSubmit={(v) => rent.mutate(v)} error={rent.error} />
      </Section>
      <Section title={t("instruments.rentals")}>
        <Table rows={rentals.data} columns={[
          [t("instruments.instrument"), (r) => `${r.number} ${r.type}`],
          [t("timetable.student"), (r) => r.student],
          [t("instruments.from"), (r) => r.from_day],
          [t("instruments.returned"), (r) => r.returned_on && `${r.returned_on} (${t(`instruments.${r.return_condition}`)})`],
          [t("instruments.deposit"), (r) => (r.deposit_to_repay ? t("instruments.toRepay", { amount: r.deposit_to_repay }) : r.deposit_repaid_on && t("instruments.repaidOn", { day: r.deposit_repaid_on }))],
          ["", (r) => (
            <>
              {!r.returned_on && ["good", "damaged"].map((condition) => <button type="button" className="link" key={condition} onClick={() => window.confirm(t("instruments.reallyReturn")) && back.mutate({ id: r.id, condition })}>{t(`instruments.return_${condition}`)}</button>)}
              {r.deposit_to_repay > 0 && <button type="button" className="link" onClick={() => window.confirm(t("instruments.reallyRepaid", { amount: r.deposit_to_repay })) && repaid.mutate(r.id)}>{t("instruments.markRepaid")}</button>}
            </>
          )],
        ]} />
        <ErrorText error={back.error ?? repaid.error ?? rentals.error} />
      </Section>
    </>
  );
}
