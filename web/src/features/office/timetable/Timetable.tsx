import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { addDays, LessonTable, useWeek, WeekPicker, type Lesson } from "../../../components/lessons";
import { ErrorText, Form, Section, Table, type Field, type Values } from "../../../components/ui";
import { useWeekdays } from "../setup/Setup";

type Named = { id: string; name: string };
type Course = { id: string; kind: string; name_cs: string };
type Term = { id: string; number: number; first_day: string; last_day: string };
type Family = { students: { id: string; name: string }[]; contacts: { name: string }[] };
type Group = { id: string; course_id: string; term_id: string; teacher_id: string; weekday: number; start: string; size_limit: number; members: number };
type Enrolment = { id: string; student: string; course_cs: string; teacher: string; room: string; weekday: number; start: string; state: string; group_id: string | null };

function useOptions() {
  const courses = useGet<Course[]>("school", "/courses");
  const terms = useGet<Term[]>("school", "/terms");
  const teachers = useGet<Named[]>("school", "/teachers");
  const rooms = useGet<Named[]>("school", "/rooms");
  const families = useGet<Family[]>("school", "/families");
  const pairs = (rows?: Named[]): [string, string][] => rows?.map((r) => [r.id, r.name]) ?? [];
  return {
    courses: courses.data ?? [],
    terms: (terms.data ?? []).map((x): [string, string] => [x.id, `${x.number}. (${x.first_day} – ${x.last_day})`]),
    teachers: pairs(teachers.data),
    rooms: pairs(rooms.data),
    students: (families.data ?? []).flatMap((f) => f.students.map((s): [string, string] => [s.id, `${s.name} (${f.contacts[0]?.name ?? ""})`])),
  };
}

/** Days from the first to the last, both included. */
function range(first: string, last: string): string[] {
  const days = [first];
  while (days[days.length - 1] < last && days.length < 100) days.push(addDays(days[days.length - 1], 1));
  return days;
}

type Preview = { lessons: { day: string; start: string; students: { name: string }[] }[] };

async function previewThenConfirm(path: string, body: object, question: string) {
  const preview = await api<Preview>("school", path, { body: { ...body, confirm: false } });
  const lines = preview.lessons.map((l) => `${l.day} ${l.start} ${l.students.map((s) => s.name).join(", ")}`);
  if (window.confirm(`${question} (${preview.lessons.length})\n${lines.join("\n")}`)) {
    await api("school", path, { body: { ...body, confirm: true } });
  }
}

export function Timetable() {
  const { t } = useTranslation();
  const weekdays = useWeekdays();
  const options = useOptions();
  const week = useWeek();
  const [filter, setFilter] = useState("");
  const [round, setRound] = useState(0);
  const [moving, setMoving] = useState<Lesson | null>(null);
  const done = () => setRound((n) => n + 1);
  const groups = useGet<Group[]>("school", "/groups");
  const enrolments = useGet<Enrolment[]>("school", "/enrolments");
  const course = (id: string) => options.courses.find((c) => c.id === id)?.name_cs ?? "";
  const label = (pairs: [string, string][], id: string) => pairs.find(([v]) => v === id)?.[1] ?? "";

  const when: Field[] = [
    { name: "teacher_id", label: t("accounts.teacher"), type: "select", options: options.teachers },
    { name: "room_id", label: t("timetable.room"), type: "select", options: options.rooms },
    { name: "weekday", label: t("setup.weekday"), type: "select", options: weekdays },
    { name: "start", label: t("setup.from"), type: "time" },
  ];
  const courseField = (kind: string): Field => ({
    name: "course_id", label: t("setup.course"), type: "select",
    options: options.courses.filter((c) => c.kind === kind).map((c) => [c.id, c.name_cs]),
  });
  const termField: Field = { name: "term_id", label: t("timetable.term"), type: "select", options: options.terms };
  const studentField: Field = { name: "student_id", label: t("timetable.student"), type: "select", options: options.students };
  const startsOn: Field = { name: "starts_on", label: t("timetable.startsOn"), type: "date", required: false };
  const numbers = (v: Values, ...names: string[]) => ({ ...v, ...Object.fromEntries(names.map((n) => [n, Number(v[n])])) });

  const individual = useSend((v: Values) => api("school", "/enrolments", { body: { ...numbers(v, "weekday"), starts_on: v.starts_on || null } }), done);
  const group = useSend((v: Values) => api("school", "/groups", { body: numbers(v, "weekday", "size_limit", "min_age", "max_age") }), done);
  const join = useSend((v: Values) => api("school", "/enrolments", { body: { ...v, starts_on: v.starts_on || null } }), done);
  const cancelDays = useSend((v: Values) => previewThenConfirm(`/teachers/${v.teacher_id}/cancel-days`, { days: range(String(v.first), String(v.last || v.first)) }, t("timetable.cancelThese")), done);
  const cancelOne = useSend((l: Lesson) => previewThenConfirm("/lessons/cancel", { lesson_ids: [l.id] }, t("timetable.cancelThese")), done);
  const move = useSend((v: Values) => api("school", `/lessons/${moving!.id}/move`, { body: v }), () => { setMoving(null); done(); });

  const shown = week.lessons.data?.filter((l) => !filter || l.room_id === filter || l.teacher_id === filter);
  return (
    <>
      <Section title={t("nav.timetable")}>
        <WeekPicker monday={week.monday} setMonday={week.setMonday} />
        <label>
          {t("timetable.show")}{" "}
          <select name="filter" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">{t("timetable.all")}</option>
            <optgroup label={t("timetable.room")}>{options.rooms.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</optgroup>
            <optgroup label={t("accounts.teacher")}>{options.teachers.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</optgroup>
          </select>
        </label>
        <LessonTable rows={shown} error={week.lessons.error ?? cancelOne.error} extra={[["", (l) => (
          <span className="row">
            {l.state === "planned" && <button type="button" className="link" onClick={() => cancelOne.mutate(l)}>{t("timetable.cancelBySchool")}</button>}
            {l.group_id && l.state.startsWith("cancelled") && <button type="button" className="link" onClick={() => setMoving(l)}>{t("timetable.move")}</button>}
          </span>
        )]]} />
        {moving && (
          <>
            <h2>{t("timetable.move")}: {moving.day} {moving.start.slice(0, 5)}</h2>
            <Form fields={[
              { name: "day", label: t("setup.day"), type: "date" },
              { name: "start", label: t("setup.from"), type: "time", value: moving.start.slice(0, 5) },
            ]} submit={t("timetable.move")} onSubmit={(v) => move.mutate(v)} error={move.error} />
          </>
        )}
      </Section>
      <Section title={t("timetable.newLesson")}>
        <Form key={round} fields={[studentField, courseField("individual"), termField, ...when, startsOn]} submit={t("common.save")} onSubmit={(v) => individual.mutate(v)} error={individual.error} />
      </Section>
      <Section title={t("timetable.newGroup")}>
        <Form key={round} fields={[
          courseField("group"), termField, ...when,
          { name: "size_limit", label: t("timetable.sizeLimit"), type: "number" },
          { name: "min_age", label: t("timetable.minAge"), type: "number" },
          { name: "max_age", label: t("timetable.maxAge"), type: "number" },
        ]} submit={t("common.save")} onSubmit={(v) => group.mutate(v)} error={group.error} />
      </Section>
      <Section title={t("timetable.groups")}>
        <Table rows={groups.data} columns={[
          [t("setup.course"), (g) => course(g.course_id)],
          [t("accounts.teacher"), (g) => label(options.teachers, g.teacher_id)],
          [t("setup.weekday"), (g) => `${weekdays[g.weekday][1]} ${g.start.slice(0, 5)}`],
          [t("families.students"), (g) => `${g.members} / ${g.size_limit}`],
        ]} />
        <Form key={round} fields={[
          studentField,
          { name: "group_id", label: t("timetable.group"), type: "select", options: groups.data?.map((g) => [g.id, `${course(g.course_id)} ${weekdays[g.weekday][1]} ${g.start.slice(0, 5)}`]) },
          startsOn,
        ]} submit={t("timetable.join")} onSubmit={(v) => join.mutate(v)} error={join.error} />
      </Section>
      <Section title={t("timetable.cancelDays")}>
        <Form key={round} fields={[
          { name: "teacher_id", label: t("accounts.teacher"), type: "select", options: options.teachers },
          { name: "first", label: t("setup.firstDay"), type: "date" },
          { name: "last", label: t("setup.lastDay"), type: "date", required: false },
        ]} submit={t("timetable.cancelDays")} onSubmit={(v) => cancelDays.mutate(v)} error={cancelDays.error} />
      </Section>
      <Section title={t("timetable.enrolments")}>
        <Table rows={enrolments.data} columns={[
          [t("timetable.student"), (e) => e.student],
          [t("setup.course"), (e) => e.course_cs],
          [t("accounts.teacher"), (e) => e.teacher],
          [t("setup.weekday"), (e) => `${weekdays[e.weekday][1]} ${e.start.slice(0, 5)}, ${e.room}`],
          [t("timetable.state"), (e) => t(`enrolmentStates.${e.state}`)],
        ]} />
        <ErrorText error={enrolments.error} />
      </Section>
    </>
  );
}
