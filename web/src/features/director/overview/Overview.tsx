import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useGet } from "../../../api/hooks";
import { ErrorText, Section, Table } from "../../../components/ui";

type Term = { id: string; number: number; first_day: string; last_day: string };
type Course = { course_cs: string; course_en: string };
type Students = Course & { instrument: string | null; students: number; waiting: number };
type Outcomes = Course & { held: number; excused: number; not_excused: number; cancelled: number };
type Room = { building: string; room: string; booked_minutes: number; open_minutes: number };
type Hours = { teacher: string; individual_minutes: number; group_minutes: number };
type Unpaid = { invoices: { id: string; number: string; due_on: string; owed: string; family: { name: string }[] }[]; total_owed: string };

const today = () => new Date().toLocaleDateString("sv-SE");
const hours = (minutes: number) => (minutes / 60).toFixed(2);

export function Overview() {
  const { t, i18n } = useTranslation();
  const name = (c: Course) => (i18n.language === "cs" ? c.course_cs : c.course_en);
  const terms = useGet<Term[]>("school", "/terms");
  const [chosen, setChosen] = useState("");
  const [week, setWeek] = useState(today);
  const [month, setMonth] = useState(() => today().slice(0, 7));
  const current = terms.data?.find((x) => x.first_day <= today() && today() <= x.last_day) ?? terms.data?.[0];
  const term = chosen || current?.id;
  const students = useGet<Students[]>("school", `/reports/students?term_id=${term}`, !!term);
  const outcomes = useGet<Outcomes[]>("school", `/reports/lessons?term_id=${term}`, !!term);
  const rooms = useGet<Room[]>("school", `/reports/rooms?week=${week}`, !!week);
  const taught = useGet<Hours[]>("school", `/reports/teacher-hours?month=${month}`, !!month);
  const unpaid = useGet<Unpaid>("billing", "/reports/unpaid");
  return (
    <>
      <label>
        {t("overview.term")}
        <select value={term ?? ""} onChange={(e) => setChosen(e.target.value)}>
          {terms.data?.map((x) => <option key={x.id} value={x.id}>{x.first_day} – {x.last_day}</option>)}
        </select>
      </label>
      <Section title={t("overview.students")}>
        <Table rows={students.data} columns={[
          [t("overview.course"), name],
          [t("overview.studying"), (x) => x.students],
          [t("overview.waiting"), (x) => x.waiting],
        ]} />
        <ErrorText error={students.error} />
      </Section>
      <Section title={t("overview.outcomes")}>
        <Table rows={outcomes.data} columns={[
          [t("overview.course"), name],
          [t("overview.held"), (x) => x.held],
          [t("overview.excused"), (x) => x.excused],
          [t("overview.notExcused"), (x) => x.not_excused],
          [t("overview.cancelled"), (x) => x.cancelled],
        ]} />
        <ErrorText error={outcomes.error} />
      </Section>
      <Section title={t("overview.rooms")}>
        <label>{t("overview.week")}<input type="date" value={week} onChange={(e) => setWeek(e.target.value)} /></label>
        <Table rows={rooms.data} columns={[
          [t("overview.room"), (x) => `${x.building}, ${x.room}`],
          [t("overview.booked"), (x) => `${hours(x.booked_minutes)} / ${hours(x.open_minutes)} h`],
          ["%", (x) => (x.open_minutes ? Math.round((100 * x.booked_minutes) / x.open_minutes) : "–")],
        ]} />
        <ErrorText error={rooms.error} />
      </Section>
      <Section title={t("overview.teacherHours")}>
        <label>{t("months.month")}<input type="month" value={month} onChange={(e) => setMonth(e.target.value)} /></label>
        <Table rows={taught.data} columns={[
          [t("accounts.teacher"), (x) => x.teacher],
          [t("months.individual"), (x) => `${hours(x.individual_minutes)} h`],
          [t("months.group"), (x) => `${hours(x.group_minutes)} h`],
        ]} />
        <ErrorText error={taught.error} />
      </Section>
      <Section title={t("overview.unpaid")}>
        <p><strong>{t("overview.totalOwed", { amount: unpaid.data?.total_owed ?? "–" })}</strong></p>
        <Table rows={unpaid.data?.invoices} columns={[
          [t("overview.invoice"), (x) => x.number],
          [t("billing.family"), (x) => x.family.map((c) => c.name).join(", ")],
          [t("overview.due"), (x) => x.due_on],
          [t("billing.owed"), (x) => `${x.owed} Kč`],
        ]} />
        <ErrorText error={unpaid.error} />
      </Section>
    </>
  );
}
