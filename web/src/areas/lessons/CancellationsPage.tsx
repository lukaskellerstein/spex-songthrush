/** A teacher's illness or a day the school closes: all those lessons in one step. */
import { useState } from "react";

import { lessons, type CancelBy, type CancelledRange } from "../../api/lessons";
import { school } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { Check, TextField } from "../joining/fields";

export function CancellationsPage() {
  const { t, language } = useI18n();
  const teachers = useLoad(school.teachers);
  const empty = { by: "teacher" as CancelBy, teacher_id: "", from: "", to: "", include_started: false };
  const [form, setForm] = useState(empty);
  const [result, setResult] = useState<CancelledRange | null>(null);
  const submit = useSubmit();
  const set = (change: Partial<typeof form>) => {
    submit.touched();
    setResult(null);
    setForm({ ...form, ...change });
  };

  async function send() {
    const who = teachers.data?.find((teacher) => teacher.id === form.teacher_id)?.name;
    const question = t("cancellations.confirm", {
      who: who ?? t("timetable.allTeachers"),
      from: formatDate(form.from, language),
      to: formatDate(form.to, language),
    });
    const started = form.include_started ? ` ${t("cancellations.startedWarning")}` : "";
    if (!window.confirm(question + started)) return;
    setResult(await lessons.cancelRange({ ...form, teacher_id: form.teacher_id || null }));
  }

  return (
    <>
      <h1>{t("cancellations.title")}</h1>
      <p className="muted">{t("cancellations.hint")}</p>
      <ErrorMessage error={teachers.error} />
      <form aria-label={t("cancellations.title")} onSubmit={submit.onSubmit(send)}>
        <label>
          {t("cancellations.by")}
          <select value={form.by} onChange={(e) => set({ by: e.target.value as CancelBy })}>
            <option value="teacher">{t("cancellations.byTeacher")}</option>
            <option value="school">{t("cancellations.bySchool")}</option>
          </select>
        </label>
        <label>
          {t("place.teacher")}
          <select
            required={form.by === "teacher"}
            value={form.teacher_id}
            onChange={(e) => set({ teacher_id: e.target.value })}
          >
            <option value="">{t(form.by === "teacher" ? "common.choose" : "timetable.allTeachers")}</option>
            {teachers.data?.map((teacher) => (
              <option key={teacher.id} value={teacher.id}>
                {teacher.name}
              </option>
            ))}
          </select>
        </label>
        <TextField label={t("common.from")} type="date" value={form.from} onChange={(from) => set({ from })} />
        <TextField label={t("common.to")} type="date" value={form.to} onChange={(to) => set({ to })} />
        <Check
          label={t("cancellations.includeStarted")}
          checked={form.include_started}
          onChange={(include_started) => set({ include_started })}
        />
        <p className="muted">{t("cancellations.startedHint")}</p>
        <button disabled={submit.busy}>{t("cancellations.send")}</button>
        {result && (
          <div role="status">
            <p>{t("cancellations.done", { ...result })}</p>
            {result.started_skipped > 0 && (
              <p>{t("cancellations.skipped", { started: result.started_skipped })}</p>
            )}
          </div>
        )}
        <ErrorMessage error={submit.error} />
      </form>
    </>
  );
}
