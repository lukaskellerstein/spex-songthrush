import { useState } from "react";

import { joining, type GroupSlot } from "../../api/joining";
import { school, type Weekday, type Year } from "../../api/school";
import { formatDate } from "../../components/format";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { loadSetup, TeacherAndRoom, useGroupLabel, WeekdaySelect, type Setup } from "./ApplicationCard";
import { TextField, useCourseName } from "./fields";
import { ChangeForm } from "./Placements";

/** The weekly slot of each group course in a term. */
export function GroupsPage() {
  const { t } = useI18n();
  const setup = useLoad(loadSetup);
  const years = useLoad(school.years);
  const error = setup.error ?? years.error;
  return (
    <>
      <h1>{t("groups.title")}</h1>
      <ErrorMessage error={error} />
      {(setup.data === null || years.data === null) && !error && <p>{t("app.loading")}</p>}
      {setup.data?.groups.length === 0 && <p className="muted">{t("groups.empty")}</p>}
      {setup.data?.groups.map((group) => (
        <GroupCard key={group.id} group={group} setup={setup.data!} onChanged={setup.reload} />
      ))}
      {setup.data && years.data && <GroupForm setup={setup.data} years={years.data} onSaved={setup.reload} />}
    </>
  );
}

function GroupCard({
  group,
  setup,
  onChanged,
}: {
  group: GroupSlot;
  setup: Setup;
  onChanged: () => Promise<void>;
}) {
  const { t, language } = useI18n();
  const courseName = useCourseName();
  const label = useGroupLabel();
  const removal = useSubmit();
  const name = courseName(group.course);

  function remove() {
    if (!window.confirm(t("groups.deleteConfirm", { name }))) return;
    removal.run(async () => {
      await joining.deleteGroup(group.id);
      await onChanged();
    });
  }

  return (
    <section className="card" aria-label={name}>
      <h2>{name}</h2>
      <p>{label(group)}</p>
      {group.from && <p>{t("groups.from", { date: formatDate(group.from, language) })}</p>}
      <details>
        <summary>{t("placement.change")}</summary>
        <ChangeForm
          group
          name={name}
          setup={setup}
          initial={group}
          onChange={async (change) => {
            const answer = await joining.changeGroup(group.id, change);
            await onChanged();
            return answer;
          }}
        />
      </details>
      <button type="button" className="secondary" disabled={removal.busy} onClick={remove}>
        {t("common.delete")}
      </button>
      <ErrorMessage error={removal.error} />
    </section>
  );
}

function GroupForm({ setup, years, onSaved }: { setup: Setup; years: Year[]; onSaved: () => Promise<void> }) {
  const { t, language } = useI18n();
  const empty = { course_id: "", term_id: "", teacher_id: "", room_id: "", weekday: 0 as Weekday, start: "" };
  const [form, setForm] = useState(empty);
  const submit = useSubmit();
  const set = (change: Partial<typeof form>) => setForm({ ...form, ...change });
  return (
    <form
      aria-label={t("groups.new")}
      onSubmit={submit.onSubmit(async () => {
        await joining.createGroup(form);
        setForm(empty);
        await onSaved();
      })}
    >
      <h2>{t("groups.new")}</h2>
      <label>
        {t("applications.course")}
        <select required value={form.course_id} onChange={(e) => set({ course_id: e.target.value })}>
          <option value="">{t("common.choose")}</option>
          {setup.courses
            .filter((c) => c.kind === "group")
            .map((c) => (
              <option key={c.id} value={c.id}>
                {language === "cs" ? c.name_cs : c.name_en}
              </option>
            ))}
        </select>
      </label>
      <label>
        {t("groups.term")}
        <select required value={form.term_id} onChange={(e) => set({ term_id: e.target.value })}>
          <option value="">{t("common.choose")}</option>
          {years.flatMap((year) =>
            year.terms.map((term) => (
              <option key={term.id} value={term.id}>
                {year.name}, {t("years.term", { number: term.number })}
              </option>
            )),
          )}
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
      <button disabled={submit.busy}>{t("groups.create")}</button>
      <ErrorMessage error={submit.error} />
    </form>
  );
}
