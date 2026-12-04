/** One lesson as staff see it: who is in it, marks and notes, cancelling. */
import { useState } from "react";

import { lessons, MARKS, type CancelBy, type Mark, type StaffLesson } from "../../api/lessons";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate } from "../../components/format";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { TextField, useCourseName } from "../joining/fields";

export function useLessonTitle() {
  const { language } = useI18n();
  const courseName = useCourseName();
  return (lesson: StaffLesson) =>
    `${formatDate(lesson.date, language)} ${lesson.start}, ${courseName(lesson.course)}, ` +
    lesson.students.map((s) => s.name).join(", ");
}

/** Begun, on, and someone without a mark, in a month that can still change: as the
 * month's close counts it (school `/unmarked`). */
export function isUnmarked(lesson: StaffLesson): boolean {
  return (
    lesson.status === "scheduled" && lesson.started && !lesson.locked && lesson.students.some((s) => s.mark === null)
  );
}

export function LessonBadges({ lesson }: { lesson: StaffLesson }) {
  const { t } = useI18n();
  return (
    <>
      {lesson.origin !== "regular" && <span className="badge">{t(`lesson.origin.${lesson.origin}`)}</span>}
      {lesson.status === "cancelled" && (
        <p className="error">{t(`lesson.cancelledBy.${lesson.cancelled_by!}`)}</p>
      )}
      {lesson.locked && <p className="muted">{t("lesson.locked")}</p>}
    </>
  );
}

export function LessonCard({
  lesson,
  role,
  onChanged,
}: {
  lesson: StaffLesson;
  role: "office" | "teacher";
  onChanged: () => Promise<void>;
}) {
  const { t } = useI18n();
  const title = useLessonTitle()(lesson);
  const submit = useSubmit();
  const initial = () =>
    Object.fromEntries(lesson.students.map((s) => [s.student_id, { mark: s.mark ?? "", note: s.note }]));
  const [form, setForm] = useState<Record<string, { mark: string; note: string }>>(initial);
  const [reason, setReason] = useState("");
  const set = (id: string, change: Partial<{ mark: string; note: string }>) => {
    submit.touched();
    setForm({ ...form, [id]: { ...form[id], ...change } });
  };
  const marked = lesson.students
    .filter((s) => form[s.student_id]?.mark)
    .map((s) => ({
      student_id: s.student_id,
      mark: form[s.student_id].mark as Mark,
      note: form[s.student_id].note,
    }));
  // A note is saved only with a mark: do not drop one silently.
  const unsavedNote = lesson.students.some(
    (s) => form[s.student_id] && !form[s.student_id].mark && form[s.student_id].note !== s.note,
  );
  const cancelled = lesson.status === "cancelled";
  // Only the office takes back a cancellation by the school.
  const officeRestores = role === "teacher" && lesson.cancelled_by === "school";
  const canMark = lesson.started && !lesson.locked && !officeRestores;
  // The office excuses for a parent who phones, by the parent's own rule.
  const canExcuse = role === "office" && !cancelled && !lesson.started && !lesson.locked;
  // A booked make-up this early is cancelled by the parent, not excused.
  const bookedEarly = lesson.origin === "makeup" && lesson.excuse_in_time;

  function excuse(studentId: string, name: string) {
    const question = lesson.excuse_in_time ? "lesson.excuseConfirm" : "lesson.excuseLateConfirm";
    if (!window.confirm(t(question, { name }))) return;
    submit.run(async () => {
      await lessons.excuseFor(lesson.id, studentId);
      await onChanged();
    });
  }
  // A teacher cancels only a lesson that has started, and only as the teacher.
  const cancellers: CancelBy[] =
    lesson.locked || cancelled ? [] : role === "office" ? ["teacher", "school"] : lesson.started ? ["teacher"] : [];

  function save() {
    if (cancelled && !window.confirm(t("lesson.restoreConfirm"))) return;
    submit.run(async () => {
      await lessons.mark(lesson.id, marked);
      await onChanged();
    });
  }

  function cancel(by: CancelBy) {
    if (!window.confirm(t("lesson.cancelConfirm", { name: title }))) return;
    submit.run(async () => {
      await lessons.cancel(lesson.id, by, reason);
      await onChanged();
    });
  }

  return (
    <section className="card" aria-label={title}>
      <h3>
        {lesson.start} ({t("common.minutes", { minutes: lesson.minutes })})
      </h3>
      <p>
        {title} · {lesson.teacher_name} · {lesson.building}, {lesson.room}
      </p>
      <LessonBadges lesson={lesson} />
      {isUnmarked(lesson) && <span className="badge warn">{t("lesson.unmarkedBadge")}</span>}
      {role === "office" && lesson.teacher_active === false && !cancelled && !lesson.started && (
        <p className="error">{t("lesson.teacherInactive")}</p>
      )}
      <details>
        <summary>{t("lesson.students")}</summary>
        {lesson.students.map((student) => (
          <fieldset key={student.student_id}>
            <legend>{student.name}</legend>
            <p className="muted">
              <a href={`tel:${student.phone}`}>{student.phone}</a> ·{" "}
              <a href={`mailto:${student.email}`}>{student.email}</a>
            </p>
            {canExcuse && !student.mark && !bookedEarly && (
              <button type="button" disabled={submit.busy} onClick={() => excuse(student.student_id, student.name)}>
                {t("lesson.excuseFor")}
              </button>
            )}
            {student.mark && student.marked_by === "parent" && (
              <p>
                {t("lesson.parentExcused")}: {t(`mark.${student.mark}`)}
              </p>
            )}
            {canMark ? (
              <>
                <label>
                  {t("lesson.mark")}
                  <select
                    value={form[student.student_id]?.mark ?? ""}
                    onChange={(e) => set(student.student_id, { mark: e.target.value })}
                  >
                    <option value="">{t("lesson.unmarked")}</option>
                    {MARKS.map((mark) => (
                      <option key={mark} value={mark}>
                        {t(`mark.${mark}`)}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  {t("lesson.note")}
                  <textarea
                    maxLength={1000}
                    value={form[student.student_id]?.note ?? ""}
                    onChange={(e) => set(student.student_id, { note: e.target.value })}
                  />
                </label>
              </>
            ) : (
              <>
                {student.mark && student.marked_by === "staff" && <p>{t(`mark.${student.mark}`)}</p>}
                {student.note && <p>{student.note}</p>}
              </>
            )}
          </fieldset>
        ))}
        {canMark && (
          <button type="button" disabled={submit.busy || marked.length === 0 || unsavedNote} onClick={save}>
            {t(cancelled ? "lesson.restore" : "lesson.save")}
          </button>
        )}
        {canMark && unsavedNote && <p className="muted">{t("lesson.noteNeedsMark")}</p>}
        {!lesson.started && !cancelled && <p className="muted">{t("lesson.notStarted")}</p>}
        {officeRestores && lesson.started && <p className="muted">{t("lesson.officeRestores")}</p>}
        {cancellers.length > 0 && (
          <>
            <TextField
              label={t("lesson.cancelNote")}
              required={false}
              maxLength={1000}
              value={reason}
              onChange={setReason}
            />
            <div className="actions">
              {cancellers.map((by) => (
                <button key={by} type="button" disabled={submit.busy} onClick={() => cancel(by)}>
                  {t(`lesson.cancel.${by}`)}
                </button>
              ))}
            </div>
          </>
        )}
        {submit.done && <p role="status">{t("common.saved")}</p>}
        <ErrorMessage error={submit.error} />
      </details>
    </section>
  );
}
