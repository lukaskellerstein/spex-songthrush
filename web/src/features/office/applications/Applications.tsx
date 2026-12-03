import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Form, Section, Table, type Field, type Values } from "../../../components/ui";
import { useWeekdays } from "../setup/Setup";

type Application = {
  id: string; child_name: string; birth_date: string; contact_name: string; email: string; phone: string;
  course_id: string; course_cs: string; course_kind: string; preferred_times: string; experience: string;
  submitted_at: string; state: string; first_waiting?: { child_name: string } | null;
  offer: { weekday: number; start: string; teacher: string } | null; trial: { day: string; start: string } | null;
};
type Waiting = { key: string; course_cs: string; instrument: string | null; place_free: boolean | null; applications: { id: string; child_name: string; submitted_at: string }[] };
type Named = { id: string; name: string };
type Group = { id: string; course_id: string; weekday: number; start: string; members: number; size_limit: number };
type Term = { id: string; number: number; first_day: string; last_day: string };
type Lesson = { id: string; group_id: string | null; day: string; start: string; course_id: string; state: string };

const OPEN = ["new", "trial_booked", "waiting", "offered"];

export function Applications() {
  const { t } = useTranslation();
  const weekdays = useWeekdays();
  const applications = useGet<Application[]>("school", "/applications");
  const waiting = useGet<Waiting[]>("school", "/waiting-lists");
  const teachers = useGet<Named[]>("school", "/teachers");
  const rooms = useGet<Named[]>("school", "/rooms");
  const terms = useGet<Term[]>("school", "/terms");
  const groups = useGet<Group[]>("school", "/groups");
  const [today] = useState(() => new Date().toLocaleDateString("sv-SE"));
  const lessons = useGet<Lesson[]>("school", `/lessons?first=${today}&last=${new Date(Date.now() + 28 * 864e5).toLocaleDateString("sv-SE")}`);
  const [selected, setSelected] = useState<string | null>(null);
  const [first, setFirst] = useState<string | null>(null);
  const found = applications.data?.find((a) => a.id === selected);
  const group = found?.course_kind === "group";

  const act = useSend(
    async ({ action, body }: { action: string; body?: object }) => {
      const answer = await api<Application>("school", `/applications/${selected}/${action}`, { body: body ?? {} });
      setFirst(answer.first_waiting?.child_name ?? null);
    },
  );
  const pairs = (rows?: Named[]): [string, string][] => rows?.map((r) => [r.id, r.name]) ?? [];
  const slot: Field[] = [
    { name: "teacher_id", label: t("accounts.teacher"), type: "select", options: pairs(teachers.data) },
    { name: "room_id", label: t("timetable.room"), type: "select", options: pairs(rooms.data) },
  ];
  const groupOptions = groups.data?.filter((g) => g.course_id === found?.course_id).map((g): [string, string] => [g.id, `${weekdays[g.weekday][1]} ${g.start.slice(0, 5)} (${g.members}/${g.size_limit})`]);
  const offerFields: Field[] = group
    ? [{ name: "group_id", label: t("timetable.group"), type: "select", options: groupOptions }]
    : [
        { name: "term_id", label: t("timetable.term"), type: "select", options: terms.data?.map((x) => [x.id, `${x.number}. (${x.first_day} – ${x.last_day})`]) },
        ...slot,
        { name: "weekday", label: t("setup.weekday"), type: "select", options: weekdays },
        { name: "start", label: t("setup.from"), type: "time" },
      ];
  const trialFields: Field[] = group
    ? [{ name: "lesson_id", label: t("applications.visit"), type: "select", options: lessons.data?.filter((l) => l.group_id && l.course_id === found?.course_id && l.state === "planned").map((l) => [l.id, `${l.day} ${l.start.slice(0, 5)}`]) }]
    : [...slot, { name: "day", label: t("setup.day"), type: "date" }, { name: "start", label: t("setup.from"), type: "time" }];
  const offer = (v: Values) => act.mutate({ action: "offer", body: group ? v : { ...v, weekday: Number(v.weekday) } });

  return (
    <>
      <Section title={t("nav.applications")}>
        <Table rows={applications.data} columns={[
          [t("apply.childName"), (a) => a.child_name],
          [t("setup.course"), (a) => a.course_cs],
          [t("families.contactName"), (a) => `${a.contact_name}, ${a.email} ${a.phone}`],
          [t("apply.times"), (a) => a.preferred_times],
          [t("timetable.state"), (a) => t(`applicationStates.${a.state}`)],
          ["", (a) => OPEN.includes(a.state) && <button type="button" className="link" onClick={() => { setSelected(a.id); setFirst(null); }}>{t("applications.handle")}</button>],
        ]} />
        {first && <p className="ok">{t("applications.firstNow", { name: first })}</p>}
        <ErrorText error={applications.error} />
      </Section>
      {found && OPEN.includes(found.state) && (
        <Section title={`${found.child_name} — ${found.course_cs}`}>
          <p>{found.birth_date} · {found.experience}</p>
          {found.trial && <p>{t("applications.trialOn", { when: `${found.trial.day} ${found.trial.start.slice(0, 5)}` })}</p>}
          {found.offer && <p>{t("applications.offered", { when: `${weekdays[found.offer.weekday][1]} ${found.offer.start.slice(0, 5)}`, teacher: found.offer.teacher })}</p>}
          <p className="row">
            {["new", "trial_booked"].includes(found.state) && <button type="button" className="secondary" onClick={() => act.mutate({ action: "wait" })}>{t("applications.toWaiting")}</button>}
            {found.state === "offered" && <button type="button" className="secondary" onClick={() => act.mutate({ action: "withdraw-offer" })}>{t("applications.withdrawOffer")}</button>}
            <button type="button" className="secondary" onClick={() => window.confirm(t("common.confirm")) && act.mutate({ action: "withdraw" })}>{t("applications.withdraw")}</button>
          </p>
          <ErrorText error={act.error} />
          {["new", "waiting"].includes(found.state) && (
            <>
              <h2>{t("applications.trial")}</h2>
              <Form key={`trial-${found.id}`} fields={trialFields} submit={t("applications.bookTrial")} onSubmit={(v) => act.mutate({ action: "trial", body: v })} />
            </>
          )}
          {found.state !== "offered" && (
            <>
              <h2>{t("applications.offer")}</h2>
              <Form key={`offer-${found.id}`} fields={offerFields} submit={t("applications.sendOffer")} onSubmit={offer} />
            </>
          )}
        </Section>
      )}
      <Section title={t("applications.waitingLists")}>
        {waiting.data?.length === 0 && <p className="muted">{t("common.nothing")}</p>}
        {waiting.data?.map((list) => (
          <div key={list.key}>
            <h3>{list.instrument ? t(`instruments.${list.instrument}`) : list.course_cs}{list.place_free && ` — ${t("applications.placeFree")}`}</h3>
            <ol>{list.applications.map((a) => <li key={a.id}>{a.child_name} ({a.submitted_at.slice(0, 10)})</li>)}</ol>
          </div>
        ))}
      </Section>
    </>
  );
}
