import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api, ApiError } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Form, Section, Table, type Field, type Values } from "../../../components/ui";

type Course = {
  id: string; name_cs: string; name_en: string; description_cs: string; description_en: string;
  first_day: string; last_day: string; start: string; minutes: number; room_id: string; teacher_id: string | null;
  min_age: number; max_age: number; min_children: number; max_children: number; price: number | null;
  state: string; cancel_reason: string | null; booked: number; paid: number; families: number;
  decide_on: string; decision_pending: boolean; started: boolean;
};
type Booking = { id: string; child: string; age: number; photo_consent: boolean; state: string; amount: number | null; contacts: { name: string; email: string; phone: string }[] };
type Money = { booking_id: string; payment_id: string; amount: number; refund_id: string | null; refund_state: string | null };
type Line = Money & { child: string; contact_name: string; email: string; phone: string; name_cs: string; first_day: string };
type Attention = { failed_refunds: Line[]; paid_without_place: Line[] };

const NUMBERS = ["minutes", "min_age", "max_age", "min_children", "max_children", "price"];

function body(values: Values) {
  return Object.fromEntries(
    Object.entries(values)
      .filter(([name, v]) => v !== "" || name.startsWith("description"))
      .map(([name, v]) => [name, NUMBERS.includes(name) ? Number(v) : v]),
  );
}

export function Summer() {
  const { t } = useTranslation();
  const courses = useGet<Course[]>("school", "/summer/courses");
  const teachers = useGet<{ id: string; name: string }[]>("school", "/teachers");
  const rooms = useGet<{ id: string; name: string; is_hall: boolean }[]>("school", "/rooms");
  const [editing, setEditing] = useState<Course>();
  const [open, setOpen] = useState<string>();
  const [round, setRound] = useState(0);
  const close = () => { setEditing(undefined); setRound((n) => n + 1); };
  const save = useSend(
    (v: Values) => editing
      ? api("school", `/summer/courses/${editing.id}`, { method: "PATCH", body: body(v) })
      : api("school", "/summer/courses", { body: body(v) }),
    close,
  );
  const publish = useSend(async (c: Course) => {
    const send = (accept_warnings: boolean) => api("school", `/summer/courses/${c.id}/publish`, { body: { accept_warnings } });
    try {
      await send(false);
    } catch (error) {
      if (!(error instanceof ApiError) || error.code !== "check_days") throw error;
      if (window.confirm(t("summer.oddDays", { days: (error.details.days as string[]).join(", ") }))) await send(true);
    }
  });
  const cancel = useSend(async (c: Course) => {
    if (window.confirm(t("summer.reallyCancel", { children: c.booked, families: c.families, total: c.paid }))) {
      await api("school", `/summer/courses/${c.id}/cancel`, { body: { confirm_bookings: c.booked } });
    }
  });
  const value = (name: keyof Course, otherwise: string | number = "") => {
    const found = editing?.[name];
    return typeof found === "string" || typeof found === "number" ? found : otherwise;
  };
  const fields: Field[] = [
    { name: "name_cs", label: t("summer.nameCs"), value: value("name_cs") },
    { name: "name_en", label: t("summer.nameEn"), value: value("name_en") },
    { name: "description_cs", label: t("summer.descriptionCs"), type: "textarea", required: false, value: value("description_cs") },
    { name: "description_en", label: t("summer.descriptionEn"), type: "textarea", required: false, value: value("description_en") },
    { name: "first_day", label: t("summer.firstDay"), type: "date", value: value("first_day") },
    { name: "start", label: t("summer.start"), type: "time", value: String(value("start", "09:00")).slice(0, 5) },
    { name: "minutes", label: t("summer.minutes"), type: "number", value: value("minutes", 180) },
    { name: "room_id", label: t("summer.room"), type: "select", required: false, options: rooms.data?.map((r) => [r.id, r.name]), value: value("room_id", rooms.data?.find((r) => r.is_hall)?.id ?? "") },
    { name: "teacher_id", label: t("accounts.teacher"), type: "select", required: false, options: teachers.data?.map((x) => [x.id, x.name]), value: value("teacher_id") },
    { name: "price", label: t("summer.price"), type: "number", required: false, value: value("price") },
    { name: "min_age", label: t("summer.minAge"), type: "number", value: value("min_age", 7) },
    { name: "max_age", label: t("summer.maxAge"), type: "number", value: value("max_age", 12) },
    { name: "min_children", label: t("summer.minChildren"), type: "number", value: value("min_children", 6) },
    { name: "max_children", label: t("summer.maxChildren"), type: "number", value: value("max_children", 12) },
  ];
  return (
    <>
      <NeedsAction />
      <Section title={t("nav.summerOffice")}>
        <Table rows={courses.data} columns={[
          [t("common.name"), (c) => c.name_cs],
          [t("summer.days"), (c) => `${c.first_day} – ${c.last_day}`],
          [t("summer.booked"), (c) => t("summer.count", { booked: c.booked, min: c.min_children, max: c.max_children })],
          [t("timetable.state"), (c) => (
            <>
              {t(`summerStates.${c.state}`)}
              {c.state === "published" && !c.decision_pending && <div className="muted">{t("summer.decidesOn", { day: c.decide_on })}</div>}
              {c.decision_pending && <div className="error">{t("summer.pending")}</div>}
            </>
          )],
          ["", (c) => (
            <div className="row">
              <button type="button" className="link" onClick={() => setOpen(c.id)}>{t("summer.children")}</button>
              {c.state !== "cancelled" && <button type="button" className="link" onClick={() => { setEditing(c); setRound((n) => n + 1); }}>{t("common.edit")}</button>}
              {c.state === "draft" && <button type="button" className="link" disabled={publish.isPending} onClick={() => publish.mutate(c)}>{t("summer.publish")}</button>}
              {c.state !== "cancelled" && !c.started && <button type="button" className="link" disabled={cancel.isPending} onClick={() => cancel.mutate(c)}>{t("summer.cancelCourse")}</button>}
            </div>
          )],
        ]} />
        <ErrorText error={publish.error ?? cancel.error ?? courses.error} />
      </Section>
      {open && <Bookings key={open} id={open} />}
      <Section title={editing ? `${t("common.edit")}: ${editing.name_cs}` : t("summer.new")}>
        <p className="muted">{t("summer.formHelp")}</p>
        <Form key={`${round}-${rooms.data ? "r" : ""}`} fields={fields} submit={t("common.save")} onSubmit={(v) => save.mutate(v)} pending={save.isPending} error={save.error} />
        {editing && <button type="button" className="link" onClick={close}>{t("common.cancel")}</button>}
      </Section>
    </>
  );
}

function Bookings({ id }: { id: string }) {
  const { t } = useTranslation();
  const course = useGet<Course & { bookings: Booking[] }>("school", `/summer/courses/${id}`);
  const money = useGet<Money[]>("billing", `/summer/courses/${id}/money`);
  const paid = (b: Booking) => money.data?.filter((m) => m.booking_id === b.id) ?? [];
  return (
    <Section title={`${t("summer.children")}: ${course.data?.name_cs ?? ""}`}>
      <Table rows={course.data?.bookings} columns={[
        [t("common.name"), (b) => b.child],
        [t("summer.age"), (b) => b.age],
        [t("summer.parents"), (b) => b.contacts.map((c) => <div key={c.email}>{c.name}, {c.email} {c.phone}</div>)],
        [t("summer.photos"), (b) => (b.photo_consent ? t("common.yes") : "—")],
        [t("timetable.state"), (b) => t(`summerBookingStates.${b.state}`)],
        [t("summer.money"), (b) => paid(b).map((m) => (
          <div key={m.payment_id}>{m.amount} Kč{m.refund_state && `, ${t(`refundStates.${m.refund_state}`)}`}</div>
        ))],
      ]} />
      <ErrorText error={course.error ?? money.error} />
    </Section>
  );
}

/** Refunds that failed and money that has no place stay here until somebody deals with them. */
function NeedsAction() {
  const { t } = useTranslation();
  const found = useGet<Attention>("billing", "/summer/attention");
  const retry = useSend((id: string) => api("billing", `/summer/refunds/${id}/retry`, { method: "POST" }));
  const byHand = useSend(async (id: string) => {
    const note = window.prompt(t("summer.howRepaid"));
    if (note) await api("billing", `/summer/refunds/${id}/by-hand`, { body: { note } });
  });
  const refund = useSend(async (line: Line) => {
    if (window.confirm(t("summer.reallyRefund", { amount: line.amount }))) {
      await api("billing", `/summer/payments/${line.payment_id}/refund`, { method: "POST" });
    }
  });
  const rows = [...(found.data?.failed_refunds ?? []), ...(found.data?.paid_without_place ?? [])];
  if (rows.length === 0) return <ErrorText error={found.error} />;
  return (
    <Section title={t("summer.needsAction")}>
      <Table rows={rows} columns={[
        [t("summer.problem"), (x) => <span className="error">{t(x.refund_id ? "summer.refundFailed" : "summer.paidNoPlace")}</span>],
        [t("common.name"), (x) => `${x.child} (${x.name_cs}, ${x.first_day})`],
        [t("summer.parents"), (x) => `${x.contact_name}, ${x.email} ${x.phone}`],
        [t("summer.money"), (x) => `${x.amount} Kč`],
        ["", (x) => x.refund_id ? (
          <div className="row">
            <button type="button" className="link" onClick={() => retry.mutate(x.refund_id!)}>{t("summer.retry")}</button>
            <button type="button" className="link" onClick={() => byHand.mutate(x.refund_id!)}>{t("summer.byHand")}</button>
          </div>
        ) : <button type="button" className="link" onClick={() => refund.mutate(x)}>{t("summer.refund")}</button>],
      ]} />
      <ErrorText error={retry.error ?? byHand.error ?? refund.error} />
    </Section>
  );
}
