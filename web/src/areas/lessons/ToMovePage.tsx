/** Cancelled group lessons waiting for a new date. */
import { useState } from "react";

import { lessons, type ToMove } from "../../api/lessons";
import { school, type Building } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { TextField } from "../joining/fields";
import { useLessonTitle } from "./LessonCard";

export function ToMovePage() {
  const { t } = useI18n();
  const waiting = useLoad(lessons.toMove);
  const buildings = useLoad(school.buildings);
  const error = waiting.error ?? buildings.error;
  return (
    <>
      <h1>{t("toMove.title")}</h1>
      <ErrorMessage error={error} />
      {(waiting.data === null || buildings.data === null) && !error && <p>{t("app.loading")}</p>}
      {waiting.data?.length === 0 && <p className="muted">{t("toMove.empty")}</p>}
      {buildings.data &&
        waiting.data?.map((lesson) => (
          <MoveCard key={lesson.id} lesson={lesson} buildings={buildings.data!} onMoved={waiting.reload} />
        ))}
    </>
  );
}

function MoveCard({
  lesson,
  buildings,
  onMoved,
}: {
  lesson: ToMove;
  buildings: Building[];
  onMoved: () => Promise<void>;
}) {
  const { t } = useI18n();
  const title = useLessonTitle()(lesson);
  const [form, setForm] = useState({ date: "", start: lesson.start, room_id: lesson.room_id });
  const submit = useSubmit();
  const set = (change: Partial<typeof form>) => {
    submit.touched();
    setForm({ ...form, ...change });
  };
  return (
    <section className="card" aria-label={title}>
      <h2>{title}</h2>
      <p>
        {lesson.teacher_name} · {lesson.building}, {lesson.room}
      </p>
      {!lesson.movable ? (
        <p className="muted">{t("toMove.locked")}</p>
      ) : (
        <form
          aria-label={t("toMove.move")}
          onSubmit={submit.onSubmit(async () => {
            await lessons.move(lesson.id, form);
            await onMoved();
          })}
        >
          <TextField label={t("toMove.date")} type="date" value={form.date} onChange={(date) => set({ date })} />
          <TextField label={t("place.time")} type="time" value={form.start} onChange={(start) => set({ start })} />
          <label>
            {t("place.room")}
            <select value={form.room_id} onChange={(e) => set({ room_id: e.target.value })}>
              {buildings.flatMap((building) =>
                building.rooms.map((room) => (
                  <option key={room.id} value={room.id}>
                    {building.name}, {room.name}
                  </option>
                )),
              )}
            </select>
          </label>
          <button disabled={submit.busy}>{t("toMove.move")}</button>
          <ErrorMessage error={submit.error} />
        </form>
      )}
    </section>
  );
}
