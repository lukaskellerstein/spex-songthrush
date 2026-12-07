import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { date, money, time, weekdayOf, WEEKDAYS } from "../i18n";
import { Card, Form, Loading, Table, useAction, useApp, useLoad, useT } from "../ui";

function useFamily() {
  return useLoad<any>("school/me");
}

export function Home() {
  const tr = useT();
  const { lang } = useApp();
  const act = useAction();
  const { data, reload } = useFamily();
  if (!data) return <Loading />;
  const name = (x: any) => (lang === "cs" ? x.course_cs : x.course_en);
  const student = (id: string) => data.students.find((s: any) => s.id === id)?.name ?? "";
  const slot = (e: any) => `${name(e)}, ${e.teacher_name}, ${WEEKDAYS[lang][e.weekday]} ${time(e.start)}, ${e.room_name}`;
  const change = (path: string) => act(async () => { await api(path, "POST"); reload(); });
  // Behind with payment: no place in a term that has not started.
  const late = (e: any) => data.family.blocked && e.term_starts > data.today;
  const offers = data.enrolments.filter((e: any) => e.status === "offered");
  const awaiting = data.enrolments.filter((e: any) => e.status === "awaiting");
  const open = data.applications.filter((a: any) => a.status !== "offered");
  return (
    <>
      {offers.length > 0 && (
        <Card title={tr("offers")}>
          {offers.some(late) && <p className="warning">{tr("error.unpaid_next_term")}</p>}
          {offers.map((e: any) => (
            <div key={e.id} className="row">
              <span><b>{e.student_name}</b>: {slot(e)} ({date(e.starts, lang)})</span>
              <button disabled={late(e)} onClick={() => change(`school/me/enrolments/${e.id}/accept`)}>{tr("accept")}</button>
              <button className="secondary" onClick={() => confirm(tr("sure")) && change(`school/me/enrolments/${e.id}/decline`)}>{tr("decline")}</button>
            </div>
          ))}
        </Card>
      )}
      {awaiting.length > 0 && (
        <Card title={tr("reenrol")}>
          {awaiting.some(late) && <p className="warning">{tr("error.unpaid_next_term")}</p>}
          {awaiting.map((e: any) => (
            <div key={e.id} className="row">
              <span><b>{e.student_name}</b>: {slot(e)}. {tr("confirmBy")} {date(e.confirm_by, lang)}</span>
              <button disabled={late(e)} onClick={() => change(`school/me/enrolments/${e.id}/confirm`)}>{tr("continue")}</button>
              <button className="secondary" onClick={() => confirm(tr("sure")) && change(`school/me/enrolments/${e.id}/stop`)}>{tr("stop")}</button>
            </div>
          ))}
        </Card>
      )}
      {open.length > 0 && (
        <Card title={tr("applications")}>
          <ul>{open.map((a: any) => <li key={a.id}>{student(a.student_id)}: {name(a)} — {tr(`status.${a.status}`)}</li>)}</ul>
        </Card>
      )}
      {data.students.map((s: any) => {
        const mine = data.lessons.filter((x: any) => x.student_id === s.id);
        const next = mine.filter((x: any) => !x.started).slice(0, 8);
        const past = mine.filter((x: any) => x.started).reverse().slice(0, 20);
        const places = data.enrolments.filter((e: any) => e.student_id === s.id && e.status === "active" && e.term_ends >= data.today);
        const kind = (x: any) => (x.kind === "regular" ? "" : ` · ${tr(x.kind)}`);
        const state = (x: any) => (x.state === "cancelled" ? tr("cancelled") : x.mark ? tr(`mark.${x.mark}`) : "");
        return (
          <Card key={s.id} title={s.name}>
            {places.length > 0 && <><h3>{tr("places")}</h3><ul>{places.map((e: any) => <li key={e.id}>{slot(e)}</li>)}</ul></>}
            <h3>{tr("upcoming")}</h3>
            <Table head={["", "", "", ""]} rows={next.map((x: any) => [
              `${weekdayOf(x.date, lang)} ${date(x.date, lang)} ${time(x.start)}`,
              `${name(x)} · ${x.teacher_name} · ${x.room_name}${kind(x)}`,
              state(x),
              x.state === "scheduled" && !x.mark && x.kind !== "trial" &&
                <button className="secondary" onClick={() => confirm(tr("excuseAsk")) && change(`school/me/lessons/${x.participant_id}/excuse`)}>{tr("excuse")}</button>,
            ])} />
            <h3>{tr("past")}</h3>
            <Table head={["", "", "", ""]} rows={past.map((x: any) => [date(x.date, lang), `${name(x)}${kind(x)}`, state(x), x.note])} />
            {data.concerts.filter((c: any) => c.student_id === s.id).map((c: any, i: number) => (
              <p key={i}>🎵 {c.title}, {date(c.date, lang)} {time(c.start)}: {c.piece}</p>
            ))}
          </Card>
        );
      })}
    </>
  );
}

export function Makeups() {
  const tr = useT();
  const { lang } = useApp();
  const act = useAction();
  const { data, reload } = useFamily();
  if (!data) return <Loading />;
  return (
    <>
      {data.family.blocked && <p className="warning">{tr("error.unpaid_block")}</p>}
      {data.makeups.length === 0 && <Card><p>{tr("noMakeups")}</p></Card>}
      {data.makeups.map((m: any) => (
        <Card key={m.participant_id} title={`${data.students.find((s: any) => s.id === m.student_id)?.name}: ${lang === "cs" ? m.lesson.course_cs : m.lesson.course_en}`}>
          <p>{tr("missed")}: {date(m.lesson.date, lang)} {time(m.lesson.start)} — {tr(`why.${m.why}`)}</p>
          {m.free_times.length === 0 && <p className="muted">{tr("noTimes")}</p>}
          {m.free_times.map((f: any) => (
            <div className="row" key={f.id}>
              <span>{weekdayOf(f.date, lang)} {date(f.date, lang)} {time(f.start)} · {f.room_name}</span>
              <button disabled={data.family.blocked}
                onClick={() => act(async () => { await api("school/me/makeups", "POST", { participant_id: m.participant_id, free_time_id: f.id }); reload(); })}>
                {tr("book")}
              </button>
            </div>
          ))}
        </Card>
      ))}
    </>
  );
}

export function Invoices() {
  const tr = useT();
  const { lang } = useApp();
  const act = useAction();
  const go = useNavigate();
  const { data } = useLoad<any[]>("billing/me/invoices");
  if (!data) return <Loading />;
  if (!data.length) return <Card><p>{tr("nothing")}</p></Card>;
  return (
    <>
      <button className="secondary noprint" onClick={() => window.print()}>{tr("print")}</button>
      {data.map((i) => (
        <Card key={i.id} title={`${tr("number")} ${i.number}`}>
          <p>{i.family_name} · {tr("term")} {i.term_label} · {tr("issued")} {date(i.issued, lang)} · {tr("due")} {date(i.due, lang)}</p>
          <Table head={["", ""]} rows={i.lines.map((l: any) => [lang === "cs" ? l.text_cs : l.text_en, money(l.amount)])} />
          <p><b>{tr("total")}: {money(i.total)}</b></p>
          {i.paid_on ? (
            <p className="ok">{tr("paid")} {date(i.paid_on, lang)}</p>
          ) : (
            <>
              <p className={i.overdue ? "warning" : ""}>{tr("remaining")}: {money(i.outstanding)} · {tr("account")} {i.bank_account} · {tr("vs")} {i.vs}</p>
              <button className="noprint" onClick={() => act(async () => go((await api(`billing/me/invoices/${i.id}/card`, "POST")).url), "")}>{tr("payCard")}</button>
            </>
          )}
        </Card>
      ))}
    </>
  );
}

export function FakeCard() {
  const tr = useT();
  const act = useAction();
  const go = useNavigate();
  const { session } = useParams();
  const { data } = useLoad<any>(`billing/fake-card/${session}`);
  if (!data) return <Loading />;
  const finish = (outcome: string) => act(async () => { await api(`billing/fake-card/${session}`, "POST", { outcome }); go("/invoices"); });
  return (
    <Card title={tr("fakeCard")}>
      <p>{data.number}: <b>{money(data.amount)}</b></p>
      {data.status === "open" && (
        <div className="row">
          <button onClick={() => finish("paid")}>{tr("payNow")}</button>
          <button className="secondary" onClick={() => finish("declined")}>{tr("declineCard")}</button>
        </div>
      )}
    </Card>
  );
}

export function Settings() {
  const tr = useT();
  const act = useAction();
  const { setLang } = useApp();
  const { data, reload } = useFamily();
  const prefs = useLoad<Record<string, boolean>>("messages/me/preferences");
  if (!data || !prefs.data) return <Loading />;

  async function download() {
    const parts = await Promise.all(["identity/export", "school/me/export", "billing/me/export", "messages/me/export"].map((p) => api(p)));
    const all = { account: parts[0], school: parts[1], billing: parts[2], messages: parts[3] };
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(all, null, 2)], { type: "application/json" }));
    link.download = "songthrush-data.json";
    link.click();
    URL.revokeObjectURL(link.href);
  }

  return (
    <>
      <Card title={tr("settings")}>
        <Form
          fields={[
            { name: "phone", label: tr("phone"), initial: data.family.phone },
            { name: "language", label: tr("language"), type: "select", options: [["cs", "Čeština"], ["en", "English"]], initial: data.family.language },
          ]}
          submit={tr("save")}
          onSubmit={(v) => act(async () => { await api("school/me", "PATCH", v); setLang(v.language); reload(); })}
        />
      </Card>
      <Card title={tr("messages")}>
        {Object.entries(prefs.data).map(([key, on]) => (
          <label className="check" key={key}>
            <input type="checkbox" checked={on}
              onChange={() => act(async () => { await api("messages/me/preferences", "PUT", { ...prefs.data, [key]: !on }); prefs.reload(); })} />
            <span>{tr(`pref.${key}`)}</span>
          </label>
        ))}
        <p className="muted">{tr("alwaysSent")}</p>
      </Card>
      <Card title={tr("photoConsent")}>
        {data.students.map((s: any) => (
          <label className="check" key={s.id}>
            <input type="checkbox" checked={!!s.photo_consent}
              onChange={() => act(async () => { await api(`school/me/students/${s.id}`, "PATCH", { photo_consent: !s.photo_consent }); reload(); })} />
            <span>{s.name}</span>
          </label>
        ))}
      </Card>
      <Card title={tr("myData")}>
        <button onClick={() => act(download, "")}>{tr("download")}</button>
      </Card>
    </>
  );
}
