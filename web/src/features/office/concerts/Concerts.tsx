import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Form, Section, Table, type Values } from "../../../components/ui";

type Item = { student_id: string; student: string; piece: string; teacher_id: string; teacher: string };
type Concert = { id: string; day: string; starts: string; ends: string; state: string; items: Item[] };
type Family = { students: { id: string; name: string }[] };
type Affected = { day: string; start: string; teacher: string; room: string };

export function Concerts() {
  const { t } = useTranslation();
  const concerts = useGet<Concert[]>("school", "/concerts");
  const families = useGet<Family[]>("school", "/families");
  const teachers = useGet<{ id: string; name: string }[]>("school", "/teachers");
  const [items, setItems] = useState<Omit<Item, "student" | "teacher">[]>([]);
  const [round, setRound] = useState(0);
  const students = families.data?.flatMap((f) => f.students) ?? [];
  const label = (rows: { id: string; name: string }[] | undefined, id: string) => rows?.find((x) => x.id === id)?.name;
  const add = useSend(
    (v: Values) => api("school", "/concerts", { body: { day: v.day, start: v.start, end: v.end, items } }),
    () => { setItems([]); setRound((n) => n + 1); },
  );
  const remove = useSend((id: string) => api("school", `/concerts/${id}`, { method: "DELETE" }));
  // The office sees the lessons that would be cancelled before it agrees.
  const confirm = useSend(async (id: string) => {
    const { lessons } = await api<{ lessons: Affected[] }>("school", `/concerts/${id}/preview`, { method: "POST" });
    const list = lessons.map((x) => `${x.day} ${x.start.slice(0, 5)} ${x.teacher}, ${x.room}`).join("\n");
    if (window.confirm(`${t("concerts.reallyConfirm", { count: lessons.length })}\n${list}`)) {
      await api("school", `/concerts/${id}/confirm`, { body: { confirm: true } });
    }
  });
  return (
    <>
      <Section title={t("concerts.plan")}>
        <ol>
          {items.map((x, i) => (
            <li key={i}>
              {label(students, x.student_id)}: {x.piece} ({label(teachers.data, x.teacher_id)})
              <button type="button" className="link" onClick={() => setItems(items.filter((_, n) => n !== i))}>{t("concerts.takeOut")}</button>
            </li>
          ))}
        </ol>
        <Form key={`item-${items.length}-${round}`} fields={[
          { name: "student_id", label: t("timetable.student"), type: "select", options: students.map((s) => [s.id, s.name]) },
          { name: "piece", label: t("concerts.piece") },
          { name: "teacher_id", label: t("accounts.teacher"), type: "select", options: teachers.data?.map((x) => [x.id, x.name]) },
        ]} submit={t("concerts.addItem")} onSubmit={(v) => setItems([...items, v as unknown as (typeof items)[number]])} />
        <Form key={round} fields={[
          { name: "day", label: t("concerts.day"), type: "date" },
          { name: "start", label: t("concerts.start"), type: "time" },
          { name: "end", label: t("concerts.end"), type: "time" },
        ]} submit={t("concerts.save")} onSubmit={(v) => add.mutate(v)} error={add.error} />
      </Section>
      <Section title={t("concerts.list")}>
        <Table rows={concerts.data} columns={[
          [t("concerts.day"), (c) => `${c.day} ${c.starts.slice(0, 5)}–${c.ends.slice(0, 5)}`],
          [t("concerts.program"), (c) => <ol>{c.items.map((x, i) => <li key={i}>{x.student}: {x.piece} ({x.teacher})</li>)}</ol>],
          [t("timetable.state"), (c) => t(`concerts.${c.state}`)],
          ["", (c) => c.state === "draft" && (
            <>
              <button type="button" className="link" onClick={() => confirm.mutate(c.id)}>{t("concerts.confirm")}</button>
              <button type="button" className="link" onClick={() => remove.mutate(c.id)}>{t("concerts.delete")}</button>
            </>
          )],
        ]} />
        <ErrorText error={confirm.error ?? remove.error ?? (concerts.error as ApiError | null)} />
      </Section>
    </>
  );
}
