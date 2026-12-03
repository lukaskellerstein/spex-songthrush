import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useSend } from "../../../api/hooks";
import type { Lesson } from "../../../components/lessons";
import { ErrorText } from "../../../components/ui";

const MARKS = ["attended", "excused", "not_excused", "cancelled_teacher"];

/** One lesson: everyone starts as "attended" (or as excused by the parent), one button saves. */
export function Marking({ lesson, done }: { lesson: Lesson; done: () => void }) {
  const { t } = useTranslation();
  const [marks, setMarks] = useState(() => lesson.students.map((s) => ({ participant_id: s.participant_id, mark: s.mark ?? "attended", note: s.note })));
  const save = useSend(() => api("school", `/lessons/${lesson.id}/marks`, { method: "PUT", body: { marks } }), done);
  const set = (i: number, change: object) => setMarks((all) => all.map((m, j) => (j === i ? { ...m, ...change } : m)));
  const cancel = useSend(
    () => api("school", `/lessons/${lesson.id}/marks`, { method: "PUT", body: { marks: marks.map((m) => ({ ...m, mark: "cancelled_teacher" })) } }),
    done,
  );
  return (
    <section className="marking">
      <h2>{lesson.day} {lesson.start.slice(0, 5)} · {lesson.room}</h2>
      {lesson.started ? (
        <form className="fields" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          {lesson.students.map((s, i) => {
            // A parent's excuse fixes excused or not excused.
            const fixed = s.excused ? s.mark : null;
            return (
              <fieldset key={s.participant_id}>
                <legend>{s.name}</legend>
                {MARKS.filter((m) => !fixed || m === fixed || m === "attended" || m === "cancelled_teacher").map((m) => (
                  <label className="check" key={m}>
                    <input type="radio" name={`mark-${i}`} checked={marks[i].mark === m} onChange={() => set(i, { mark: m })} />
                    {t(`marks.${m}`)}
                  </label>
                ))}
                <label>
                  {t("marking.note")}
                  <textarea rows={2} name={`note-${i}`} value={marks[i].note} onChange={(e) => set(i, { note: e.target.value })} />
                </label>
              </fieldset>
            );
          })}
          <button disabled={save.isPending}>{t("common.save")}</button>
          <button type="button" className="secondary" onClick={done}>{t("common.cancel")}</button>
          <ErrorText error={save.error} />
        </form>
      ) : (
        <p className="row">
          <button type="button" onClick={() => window.confirm(t("marking.confirmCancel")) && cancel.mutate()}>{t("marking.cancelLesson")}</button>
          <button type="button" className="secondary" onClick={done}>{t("common.cancel")}</button>
          <ErrorText error={cancel.error} />
        </p>
      )}
    </section>
  );
}
