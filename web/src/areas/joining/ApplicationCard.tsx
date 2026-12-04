/** One application with everything the office may do with it. Czech only. */
import { useState } from "react";
import { Link } from "react-router";

import { joining, type Application, type GroupSlot } from "../../api/joining";
import { school, WEEKDAYS, type Building, type Course, type Teacher, type Weekday } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, formatMomentDate } from "../../components/format";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { Details } from "./details";
import { TextField, useCourseName } from "./fields";

export interface Setup {
  teachers: Teacher[];
  buildings: Building[];
  courses: Course[];
  groups: GroupSlot[];
}

export async function loadSetup(): Promise<Setup> {
  const [teachers, buildings, courses, groups] = await Promise.all([
    school.teachers(),
    school.buildings(),
    school.courses(),
    joining.groups(),
  ]);
  return { teachers, buildings, courses, groups };
}

export function ApplicationCard({
  application,
  setup,
  onChanged,
  first = false,
}: {
  application: Application;
  setup: Setup | null;
  onChanged: () => Promise<unknown>;
  /** First on its waiting list. */
  first?: boolean;
}) {
  const { t, language } = useI18n();
  const courseName = useCourseName();
  const action = useSubmit();
  const [open, setOpen] = useState<"trial" | "offer" | null>(null);
  const { status, student, family, offer } = application;
  const what = courseName(application.course, application.instrument);
  const placeable = (status === "new" || status === "waiting") && family.status === "active";
  const done = async () => {
    setOpen(null);
    await onChanged();
  };

  function run(step: () => Promise<unknown>, question?: string) {
    if (question && !window.confirm(question)) return;
    setOpen(null);
    action.run(async () => {
      await step();
      await onChanged();
    });
  }
  const button = (label: string, onClick: () => void) => (
    <button type="button" disabled={action.busy} onClick={onClick}>
      {label}
    </button>
  );

  return (
    <section className="card" aria-label={`${student.name}: ${what}`}>
      <h3>
        {student.name}: {what}
        {first && " "}
        {first && <span className="badge">{t("waiting.first")}</span>}
      </h3>
      <p>
        {t(`status.${status}`)} · {t("applications.applied", { date: formatMomentDate(application.created_at, language) })} ·{" "}
        {t("child.born", { date: formatDate(student.birth_date, language) })}
      </p>
      <p>
        <Link to={`/office/families/${family.id}`}>{family.parent_name}</Link> · {family.email} · {family.phone}
        {family.status === "left" && <span className="error"> · {t("families.left")}</span>}
      </p>
      <p className="muted">
        {/* Only what the application says: no separator without a text on both sides. */}
        {[
          application.minutes ? t("common.minutes", { minutes: application.minutes }) : "",
          application.days.map((day) => t(`weekday.${day}`)).join(", "),
          application.times,
          application.experience,
          t(student.photo_consent ? "child.photoYes" : "child.photoNo"),
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
      <Details application={application} />
      <div className="actions">
        {placeable && button(t("applications.trial"), () => setOpen(open === "trial" ? null : "trial"))}
        {placeable && button(t("applications.offer"), () => setOpen(open === "offer" ? null : "offer"))}
        {(status === "new" || status === "closed") &&
          family.status === "active" &&
          button(t("applications.queue"), () => run(() => joining.queue(application.id)))}
        {(status === "new" || status === "waiting") &&
          button(t("applications.close"), () =>
            run(() => joining.close(application.id), t("applications.closeConfirm", { name: student.name })),
          )}
        {offer?.status === "open" &&
          button(t("applications.withdraw"), () =>
            run(() => joining.withdraw(offer.id), t("applications.withdrawConfirm", { name: student.name })),
          )}
      </div>
      <ErrorMessage error={action.error} />
      {placeable && open === "trial" && setup && (
        <TrialForm application={application} setup={setup} onSaved={done} />
      )}
      {placeable && open === "offer" && setup && (
        <OfferForm application={application} setup={setup} onSaved={done} />
      )}
    </section>
  );
}

export function TeacherAndRoom({
  setup,
  teacher,
  room,
  onTeacher,
  onRoom,
}: {
  setup: Setup;
  teacher: string;
  room: string;
  onTeacher: (id: string) => void;
  onRoom: (id: string) => void;
}) {
  const { t } = useI18n();
  return (
    <>
      <label>
        {t("place.teacher")}
        <select required value={teacher} onChange={(e) => onTeacher(e.target.value)}>
          <option value="">{t("common.choose")}</option>
          {setup.teachers
            .filter((x) => x.active)
            .map((x) => (
              <option key={x.id} value={x.id}>
                {x.name} ({x.instruments.map((i) => t(`instrument.${i}`)).join(", ") || t("teachers.noInstruments")})
              </option>
            ))}
        </select>
      </label>
      <label>
        {t("place.room")}
        <select required value={room} onChange={(e) => onRoom(e.target.value)}>
          <option value="">{t("common.choose")}</option>
          {setup.buildings.map((building) => (
            <optgroup key={building.id} label={building.name}>
              {building.rooms.map((x) => (
                <option key={x.id} value={x.id}>
                  {building.name}: {x.name}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
      </label>
    </>
  );
}

export function WeekdaySelect({ value, onChange }: { value: Weekday; onChange: (day: Weekday) => void }) {
  const { t } = useI18n();
  return (
    <label>
      {t("availability.weekday")}
      <select value={value} onChange={(e) => onChange(Number(e.target.value) as Weekday)}>
        {WEEKDAYS.map((day) => (
          <option key={day} value={day}>
            {t(`weekday.${day}`)}
          </option>
        ))}
      </select>
    </label>
  );
}

function TrialForm({
  application,
  setup,
  onSaved,
}: {
  application: Application;
  setup: Setup;
  onSaved: () => Promise<void>;
}) {
  const { t } = useI18n();
  const [form, setForm] = useState({
    date: "",
    start: "",
    minutes: String(application.course?.minutes ?? application.minutes ?? 30),
    teacher_id: "",
    room_id: "",
  });
  const submit = useSubmit();
  const set = (change: Partial<typeof form>) => setForm({ ...form, ...change });
  return (
    <form
      aria-label={t("applications.trialOf", { name: application.student.name })}
      onSubmit={submit.onSubmit(async () => {
        await joining.inviteToTrial(application.id, { ...form, minutes: Number(form.minutes) });
        await onSaved();
      })}
    >
      {application.trial && <p className="muted">{t("applications.trialReplaces")}</p>}
      <TextField label={t("place.date")} type="date" value={form.date} onChange={(date) => set({ date })} />
      <TextField label={t("place.time")} type="time" value={form.start} onChange={(start) => set({ start })} />
      <TextField
        label={t("courses.minutes")}
        type="number"
        value={form.minutes}
        onChange={(minutes) => set({ minutes })}
      />
      <TeacherAndRoom
        setup={setup}
        teacher={form.teacher_id}
        room={form.room_id}
        onTeacher={(teacher_id) => set({ teacher_id })}
        onRoom={(room_id) => set({ room_id })}
      />
      <button disabled={submit.busy}>{t("applications.sendTrial")}</button>
      <ErrorMessage error={submit.error} />
    </form>
  );
}

export function useGroupLabel() {
  const { t } = useI18n();
  return (group: GroupSlot) =>
    t("groups.label", {
      year: group.term.year_name,
      term: group.term.number,
      day: t(`weekday.${group.weekday}`),
      time: group.start,
      teacher: group.teacher_name,
      room: group.room,
      free: group.free ?? t("common.notSet"),
    });
}

function OfferForm({
  application,
  setup,
  onSaved,
}: {
  application: Application;
  setup: Setup;
  onSaved: () => Promise<void>;
}) {
  const { t, language } = useI18n();
  const label = useGroupLabel();
  const courses = setup.courses.filter((c) => c.kind === "individual" && c.instrument === application.instrument);
  const groups = setup.groups.filter((g) => g.course.id === application.course?.id);
  const wanted = courses.find((c) => c.minutes === application.minutes);
  const [form, setForm] = useState({
    group_id: "",
    course_id: wanted?.id ?? "",
    teacher_id: "",
    room_id: "",
    weekday: (application.days[0] ?? 0) as Weekday,
    start: "",
    start_date: "",
  });
  const submit = useSubmit();
  const set = (change: Partial<typeof form>) => setForm({ ...form, ...change });
  const group = application.course !== null;
  return (
    <form
      aria-label={t("applications.offerOf", { name: application.student.name })}
      onSubmit={submit.onSubmit(async () => {
        const { group_id, start_date, ...own } = form;
        await joining.offer(application.id, group ? { group_id, start_date } : { ...own, start_date });
        await onSaved();
      })}
    >
      {group ? (
        <>
          {groups.length === 0 && <p className="muted">{t("applications.noGroups")}</p>}
          <label>
            {t("applications.groupSlot")}
            <select required value={form.group_id} onChange={(e) => set({ group_id: e.target.value })}>
              <option value="">{t("common.choose")}</option>
              {groups.map((g) => (
                <option key={g.id} value={g.id}>
                  {label(g)}
                </option>
              ))}
            </select>
          </label>
        </>
      ) : (
        <>
          <label>
            {t("applications.course")}
            <select required value={form.course_id} onChange={(e) => set({ course_id: e.target.value })}>
              <option value="">{t("common.choose")}</option>
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {language === "cs" ? c.name_cs : c.name_en}
                </option>
              ))}
            </select>
          </label>
          <TeacherAndRoom
            setup={setup}
            teacher={form.teacher_id}
            room={form.room_id}
            onTeacher={(teacher_id) => set({ teacher_id })}
            onRoom={(room_id) => set({ room_id })}
          />
          <WeekdaySelect value={form.weekday} onChange={(weekday) => set({ weekday })} />
          <TextField label={t("place.time")} type="time" value={form.start} onChange={(start) => set({ start })} />
        </>
      )}
      <TextField
        label={t("applications.startDate")}
        type="date"
        value={form.start_date}
        onChange={(start_date) => set({ start_date })}
      />
      <button disabled={submit.busy}>{t("applications.sendOffer")}</button>
      <ErrorMessage error={submit.error} />
    </form>
  );
}
