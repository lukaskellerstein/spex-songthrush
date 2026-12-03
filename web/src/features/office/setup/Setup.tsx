import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { Crud } from "../../../components/Crud";
import { ErrorText, Form, Section, Table, type Field, type Values } from "../../../components/ui";
import { affected } from "../../../components/lessons";

type Named = { id: string; name: string };
type Year = { id: string; label: string };

export function useWeekdays(): [string, string][] {
  const { t } = useTranslation();
  return [0, 1, 2, 3, 4, 5, 6].map((d) => [String(d), t(`weekdays.${d}`)]);
}

const options = (rows: Named[] | undefined): [string, string][] => rows?.map((r) => [r.id, r.name]) ?? [];

export function Buildings() {
  const { t } = useTranslation();
  const weekdays = useWeekdays();
  const buildings = useGet<Named[]>("school", "/buildings");
  const building: Field = { name: "building_id", label: t("setup.building"), type: "select", options: options(buildings.data) };
  return (
    <>
      <Crud title={t("setup.buildings")} service="school" path="/buildings" fields={[{ name: "name", label: t("common.name") }]} />
      <Crud title={t("setup.rooms")} service="school" path="/rooms" fields={[
        building,
        { name: "name", label: t("common.name") },
        { name: "capacity", label: t("setup.capacity"), type: "number" },
        { name: "has_piano", label: t("setup.piano"), type: "checkbox" },
        { name: "has_grand", label: t("setup.grand"), type: "checkbox" },
        { name: "is_drum_room", label: t("setup.drumRoom"), type: "checkbox" },
        { name: "is_hall", label: t("setup.hall"), type: "checkbox" },
      ]} />
      <Crud title={t("setup.openingHours")} service="school" path="/opening-hours" warn={(v) => affected("/opening-hours/preview", v, t("timetable.affected"))} fields={[
        building,
        { name: "weekday", label: t("setup.weekday"), type: "select", options: weekdays },
        { name: "opens", label: t("setup.from"), type: "time" },
        { name: "closes", label: t("setup.to"), type: "time" },
      ]} />
    </>
  );
}

export function Years() {
  const { t } = useTranslation();
  const years = useGet<Year[]>("school", "/years");
  const year: Field = { name: "school_year_id", label: t("setup.year"), type: "select", options: years.data?.map((y) => [y.id, y.label]) };
  return (
    <>
      <Crud title={t("setup.years")} service="school" path="/years" fields={[{ name: "label", label: t("common.name") }]} />
      <Crud title={t("setup.terms")} service="school" path="/terms" fields={[
        year,
        { name: "number", label: t("setup.termNumber"), type: "select", options: [["1", "1"], ["2", "2"]] },
        { name: "first_day", label: t("setup.firstDay"), type: "date" },
        { name: "last_day", label: t("setup.lastDay"), type: "date" },
      ]} />
      <Crud title={t("setup.closedDays")} service="school" path="/closed-days" warn={(v) => affected("/closed-days/preview", { day: v.day }, t("timetable.affected"))} fields={[
        year,
        { name: "day", label: t("setup.day"), type: "date" },
        { name: "kind", label: t("setup.kind"), type: "select", options: [["holiday", t("setup.holiday")], ["break", t("setup.break")]] },
        { name: "name_cs", label: t("setup.nameCs") },
        { name: "name_en", label: t("setup.nameEn") },
      ]} />
    </>
  );
}

const INSTRUMENTS = ["piano", "violin", "cello", "guitar", "flute", "drums", "singing"];

export function Courses() {
  const { t } = useTranslation();
  return (
    <Crud title={t("setup.courses")} service="school" path="/courses" fields={[
      { name: "kind", label: t("setup.kind"), type: "select", options: [["individual", t("setup.individual")], ["group", t("setup.group")]] },
      { name: "instrument", label: t("setup.instrument"), type: "select", required: false, options: INSTRUMENTS.map((i) => [i, t(`instruments.${i}`)]) },
      { name: "level", label: t("setup.level"), type: "number", required: false },
      { name: "name_cs", label: t("setup.nameCs") },
      { name: "name_en", label: t("setup.nameEn") },
      { name: "minutes", label: t("setup.minutes"), type: "number" },
    ]} />
  );
}

export function Teachers() {
  const { t } = useTranslation();
  const weekdays = useWeekdays();
  const buildings = useGet<Named[]>("school", "/buildings");
  const teachers = useGet<Named[]>("school", "/teachers");
  return (
    <>
      <Crud title={t("setup.teachers")} service="school" path="/teachers" fields={[
        { name: "name", label: t("common.name") },
        { name: "email", label: t("common.email"), type: "email" },
        { name: "phone", label: t("common.phone"), required: false },
        { name: "active", label: t("setup.active"), type: "checkbox", value: true },
      ]} />
      <Crud title={t("setup.availability")} service="school" path="/availability" fields={[
        { name: "teacher_id", label: t("accounts.teacher"), type: "select", options: options(teachers.data) },
        { name: "building_id", label: t("setup.building"), type: "select", options: options(buildings.data) },
        { name: "weekday", label: t("setup.weekday"), type: "select", options: weekdays },
        { name: "starts", label: t("setup.from"), type: "time" },
        { name: "ends", label: t("setup.to"), type: "time" },
      ]} />
    </>
  );
}

type Student = { id: string; name: string; birth_date: string; plays: string };
type Family = { id: string; language: string; contacts: { name: string; email: string; phone: string }[]; students: Student[]; left_on: string | null };

export function Families() {
  const { t } = useTranslation();
  const families = useGet<Family[]>("school", "/families");
  const [selected, setSelected] = useState<string | null>(null);
  const [round, setRound] = useState(0);
  const done = () => setRound((n) => n + 1);
  const family = families.data?.find((f) => f.id === selected);
  const contactFields: Field[] = [
    { name: "language", label: t("common.language"), type: "select", options: [["cs", "Čeština"], ["en", "English"]], value: family?.language ?? "cs" },
    { name: "name", label: t("families.contactName"), value: family?.contacts[0]?.name },
    { name: "email", label: t("common.email"), type: "email", value: family?.contacts[0]?.email },
    { name: "phone", label: t("common.phone"), required: false, value: family?.contacts[0]?.phone },
    { name: "name2", label: t("families.secondName"), required: false, value: family?.contacts[1]?.name },
    { name: "email2", label: t("families.secondEmail"), type: "email", required: false, value: family?.contacts[1]?.email },
    { name: "phone2", label: t("families.secondPhone"), required: false, value: family?.contacts[1]?.phone },
  ];
  const save = useSend((v: Values) => {
    const contacts = [{ name: v.name, email: v.email, phone: v.phone }];
    if (v.email2) contacts.push({ name: v.name2 || v.name, email: v.email2, phone: v.phone2 });
    return api("school", family ? `/families/${family.id}` : "/families", { method: family ? "PUT" : "POST", body: { language: v.language, contacts } });
  }, done);
  const student = useSend((v: Values) => api("school", "/students", { body: { ...v, family_id: selected } }), done);
  return (
    <>
      <Section title={t("nav.families")}>
        <Table rows={families.data} columns={[
          [t("families.contactName"), (f) => f.contacts.map((c) => c.name).join(", ")],
          [t("common.email"), (f) => f.contacts.map((c) => c.email).join(", ")],
          [t("families.students"), (f) => f.students.map((s) => s.name).join(", ")],
          ["", (f) => <button type="button" className="link" onClick={() => setSelected(f.id)}>{t("common.edit")}</button>],
        ]} />
      </Section>
      <Section title={family ? t("common.edit") : t("families.new")}>
        <Form key={`${selected}-${round}`} fields={contactFields} submit={t("common.save")} onSubmit={(v) => save.mutate(v)} error={save.error} />
        {family && <button type="button" className="secondary" onClick={() => setSelected(null)}>{t("common.cancel")}</button>}
      </Section>
      {family && (
        <Section title={t("families.students")}>
          <Table rows={family.students} columns={[
            [t("common.name"), (s) => s.name],
            [t("families.birthDate"), (s) => s.birth_date],
            [t("families.plays"), (s) => s.plays],
          ]} />
          <Form key={round} fields={[
            { name: "name", label: t("common.name") },
            { name: "birth_date", label: t("families.birthDate"), type: "date" },
            { name: "plays", label: t("families.plays"), required: false },
          ]} submit={t("families.addStudent")} onSubmit={(v) => student.mutate(v)} />
          <ErrorText error={student.error} />
        </Section>
      )}
    </>
  );
}
