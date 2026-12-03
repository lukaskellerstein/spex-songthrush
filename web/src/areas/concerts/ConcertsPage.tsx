/** The office plans a concert: first the preview of what it takes away, then the plan. */
import { useState } from "react";

import { concerts, type ClashingLesson, type Options, type Preview } from "../../api/concerts";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { TextField } from "../joining/fields";
import { ConcertCard } from "./Program";

const NO_ENTRY = { student_id: "", piece: "", teacher_id: "" };

function Lessons({ lessons }: { lessons: ClashingLesson[] }) {
  const { language } = useI18n();
  return (
    <ul>
      {lessons.map((lesson) => (
        <li key={lesson.id}>
          {formatDate(lesson.date, language)} {lesson.start}, {lesson.course.name_cs}, {lesson.teacher_name},{" "}
          {lesson.room}: {lesson.students.join(", ")}
        </li>
      ))}
    </ul>
  );
}

function PlanForm({ options, onPlanned }: { options: Options; onPlanned: () => Promise<void> }) {
  const { t, language } = useI18n();
  const empty = { title: "", date: "", start: "18:00", minutes: "120", room_id: "", items: [NO_ENTRY] };
  const [form, setForm] = useState(empty);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [planned, setPlanned] = useState(false);
  const submit = useSubmit();

  const set = (change: Partial<typeof form>) => {
    submit.touched();
    setPreview(null);
    setPlanned(false);
    setForm({ ...form, ...change });
  };
  const setEntry = (index: number, change: Partial<typeof NO_ENTRY>) =>
    set({ items: form.items.map((item, i) => (i === index ? { ...item, ...change } : item)) });
  const body = () => ({
    date: form.date,
    start: form.start,
    minutes: Number(form.minutes),
    room_id: form.room_id || options.halls[0]?.id || "",
    items: form.items,
  });

  async function plan(seen: Preview) {
    const question = t("concerts.planConfirm", {
      date: formatDate(form.date, language),
      lessons: seen.lessons.length,
    });
    if (!window.confirm(question)) return;
    try {
      await concerts.plan({ ...body(), title: form.title, cancel_lesson_ids: seen.lessons.map((l) => l.id) });
    } catch (error) {
      setPreview(null); // what it would cancel may be something else now
      throw error;
    }
    setForm(empty);
    setPreview(null);
    setPlanned(true);
    await onPlanned();
  }

  return (
    <form
      className="wide"
      aria-label={t("concerts.new")}
      onSubmit={submit.onSubmit(async () => setPreview(await concerts.preview(body())))}
    >
      <h2>{t("concerts.new")}</h2>
      <TextField label={t("concerts.name")} value={form.title} onChange={(title) => set({ title })} />
      <TextField label={t("concerts.date")} type="date" value={form.date} onChange={(date) => set({ date })} />
      <TextField label={t("concerts.start")} type="time" value={form.start} onChange={(start) => set({ start })} />
      <TextField
        label={t("concerts.minutes")}
        type="number"
        value={form.minutes}
        onChange={(minutes) => set({ minutes })}
      />
      <label>
        {t("concerts.hall")}
        <select required value={body().room_id} onChange={(e) => set({ room_id: e.target.value })}>
          {options.halls.map((hall) => (
            <option key={hall.id} value={hall.id}>
              {hall.building}, {hall.name}
            </option>
          ))}
        </select>
      </label>
      {options.halls.length === 0 && <p className="muted">{t("concerts.noHall")}</p>}
      {form.items.map((item, index) => (
        <fieldset key={index}>
          <legend>{t("concerts.entry", { number: index + 1 })}</legend>
          <label>
            {t("concerts.student")}
            <select
              required
              value={item.student_id}
              onChange={(e) => {
                const theirs = options.students.find((s) => s.id === e.target.value)?.teacher_ids ?? [];
                setEntry(index, { student_id: e.target.value, teacher_id: theirs[0] ?? item.teacher_id });
              }}
            >
              <option value="">{t("common.choose")}</option>
              {options.students.map((student) => (
                <option key={student.id} value={student.id}>
                  {student.name} ({student.family_name})
                </option>
              ))}
            </select>
          </label>
          <TextField label={t("concerts.piece")} value={item.piece} onChange={(piece) => setEntry(index, { piece })} />
          <label>
            {t("place.teacher")}
            <select required value={item.teacher_id} onChange={(e) => setEntry(index, { teacher_id: e.target.value })}>
              <option value="">{t("common.choose")}</option>
              {options.teachers.map((teacher) => (
                <option key={teacher.id} value={teacher.id}>
                  {teacher.name}
                </option>
              ))}
            </select>
          </label>
          {form.items.length > 1 && (
            <button
              type="button"
              className="secondary"
              onClick={() => set({ items: form.items.filter((_, i) => i !== index) })}
            >
              {t("concerts.removeEntry")}
            </button>
          )}
        </fieldset>
      ))}
      <div className="actions">
        <button type="button" onClick={() => set({ items: [...form.items, NO_ENTRY] })}>
          {t("concerts.addEntry")}
        </button>
      </div>
      <p>
        <button disabled={submit.busy}>{t("concerts.preview")}</button>
      </p>
      {preview && (
        <section aria-label={t("concerts.previewTitle")}>
          <h3>{t("concerts.previewTitle")}</h3>
          {preview.lessons.length === 0 ? <p>{t("concerts.noClash")}</p> : <Lessons lessons={preview.lessons} />}
          {preview.makeup_times.length > 0 && (
            <>
              <p>{t("concerts.withdrawn")}</p>
              <ul>
                {preview.makeup_times.map((time) => (
                  <li key={time.id}>
                    {time.start}, {time.teacher_name}, {time.room}
                  </li>
                ))}
              </ul>
            </>
          )}
          <button type="button" disabled={submit.busy} onClick={() => submit.run(() => plan(preview))}>
            {t("concerts.plan")}
          </button>
        </section>
      )}
      {planned && <p role="status">{t("concerts.planned")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}

export function ConcertsPage() {
  const { t } = useI18n();
  const options = useLoad(concerts.options);
  const all = useLoad(concerts.all);
  const submit = useSubmit();
  const [released, setReleased] = useState<number | null>(null);
  return (
    <>
      <h1>{t("concerts.title")}</h1>
      <ErrorMessage error={options.error ?? all.error} />
      {options.data && <PlanForm options={options.data} onPlanned={all.reload} />}
      {all.data === null && !all.error && <p>{t("app.loading")}</p>}
      {all.data?.length === 0 && <p className="muted">{t("concerts.empty")}</p>}
      {released !== null && <p role="status">{t("concerts.stayCancelled", { lessons: released })}</p>}
      <ErrorMessage error={submit.error} />
      {all.data?.map((concert) => (
        <ConcertCard key={concert.id} concert={concert}>
          {concert.cancelled_lessons.length > 0 && (
            <details>
              <summary>{t("concerts.lessons", { lessons: concert.cancelled_lessons.length })}</summary>
              <Lessons lessons={concert.cancelled_lessons} />
            </details>
          )}
          {concert.status === "planned" && !concert.started && (
            <button
              type="button"
              className="secondary"
              disabled={submit.busy}
              onClick={() => {
                if (!window.confirm(t("concerts.cancelConfirm", { title: concert.title }))) return;
                setReleased(null);
                submit.run(async () => {
                  try {
                    const cancelled = await concerts.cancel(concert.id);
                    setReleased(cancelled.cancelled_lessons.length);
                  } finally {
                    await all.reload();
                  }
                });
              }}
            >
              {t("concerts.cancel")}
            </button>
          )}
        </ConcertCard>
      ))}
    </>
  );
}
