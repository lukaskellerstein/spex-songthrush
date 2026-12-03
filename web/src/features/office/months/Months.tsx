import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Section, Table } from "../../../components/ui";

type Line = { teacher_id: string; teacher: string; individual_minutes: number; individual_pay: number; group_minutes: number; group_pay: number };
type Month = { month: string; lines: Line[] };
type Unmarked = { teacher: string; day: string; start: string };

export function Months() {
  const { t } = useTranslation();
  const [month, setMonth] = useState("");
  const closed = useGet<Month[]>("billing", "/months");
  const close = useSend(() => api("billing", `/months/${month}/close`, { method: "POST" }));
  const unmarked = close.error instanceof ApiError && close.error.code === "lessons_unmarked" ? (close.error.details.lessons as Unmarked[]) : [];
  const send = () => {
    if (window.confirm(t("months.reallyClose", { month }))) close.mutate();
  };
  return (
    <>
      <Section title={t("months.close")}>
        <label>
          {t("months.month")}
          <input type="month" name="month" value={month} onChange={(e) => { setMonth(e.target.value); close.reset(); }} />
        </label>
        <button type="button" disabled={!month || close.isPending} onClick={send}>{t("months.closeIt")}</button>
        <ErrorText error={unmarked.length ? new ApiError(409, "lessons_unmarked") : close.error} />
        <ul>{unmarked.map((x, i) => <li key={i}>{x.day} {x.start}, {x.teacher}</li>)}</ul>
      </Section>
      {closed.data?.map((m) => (
        <Section key={m.month} title={t("months.closed", { month: m.month })}>
          <a href={`/api/billing/months/${m.month}/pay.csv`} download>{t("months.download")}</a>
          <Table rows={m.lines} columns={[
            [t("accounts.teacher"), (l) => l.teacher],
            [t("months.individual"), (l) => `${(l.individual_minutes / 60).toFixed(2)} h, ${l.individual_pay} Kč`],
            [t("months.group"), (l) => `${(l.group_minutes / 60).toFixed(2)} h, ${l.group_pay} Kč`],
          ]} />
        </Section>
      ))}
      <ErrorText error={closed.error} />
    </>
  );
}
