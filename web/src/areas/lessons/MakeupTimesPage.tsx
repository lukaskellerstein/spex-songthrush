/** The free times a teacher offers for make-up lessons. */
import { useState } from "react";

import { lessons, type MakeupTime } from "../../api/lessons";
import { LENGTHS, school, type Building } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { TextField } from "../joining/fields";

export function MakeupTimesPage() {
  const { t } = useI18n();
  const times = useLoad(lessons.makeupTimes);
  const buildings = useLoad(school.buildings);
  const error = times.error ?? buildings.error;
  return (
    <>
      <h1>{t("times.title")}</h1>
      <ErrorMessage error={error} />
      {times.data === null && !error && <p>{t("app.loading")}</p>}
      {times.data?.length === 0 && <p className="muted">{t("times.empty")}</p>}
      {times.data?.map((time) => <TimeCard key={time.id} time={time} onChanged={times.reload} />)}
      {buildings.data && <TimeForm buildings={buildings.data} onSaved={times.reload} />}
    </>
  );
}

function TimeCard({ time, onChanged }: { time: MakeupTime; onChanged: () => Promise<void> }) {
  const { t, language } = useI18n();
  const submit = useSubmit();
  const title = `${formatDate(time.date, language)} ${time.start}`;

  function withdraw() {
    if (!window.confirm(t("times.withdrawConfirm", { name: title }))) return;
    submit.run(async () => {
      await lessons.withdrawTime(time.id);
      await onChanged();
    });
  }

  return (
    <section className="card" aria-label={title}>
      <h2>{title}</h2>
      <p>
        {t("common.minutes", { minutes: time.minutes })} · {time.building}, {time.room}
      </p>
      <p>{time.status === "booked" ? t("times.booked", { name: time.student_name ?? "" }) : t("times.open")}</p>
      {time.status === "open" && (
        <button type="button" className="secondary" disabled={submit.busy} onClick={withdraw}>
          {t("times.withdraw")}
        </button>
      )}
      <ErrorMessage error={submit.error} />
    </section>
  );
}

function TimeForm({ buildings, onSaved }: { buildings: Building[]; onSaved: () => Promise<void> }) {
  const { t } = useI18n();
  const [form, setForm] = useState({ date: "", start: "", minutes: "45", room_id: "" });
  const submit = useSubmit();
  const set = (change: Partial<typeof form>) => {
    submit.touched();
    setForm({ ...form, ...change });
  };
  return (
    <form
      aria-label={t("times.new")}
      onSubmit={submit.onSubmit(async () => {
        await lessons.offerTime({ ...form, minutes: Number(form.minutes) });
        setForm({ ...form, date: "", start: "" });
        await onSaved();
      })}
    >
      <h2>{t("times.new")}</h2>
      <TextField label={t("place.date")} type="date" value={form.date} onChange={(date) => set({ date })} />
      <TextField label={t("place.time")} type="time" value={form.start} onChange={(start) => set({ start })} />
      <label>
        {t("wishes.minutes")}
        <select value={form.minutes} onChange={(e) => set({ minutes: e.target.value })}>
          {LENGTHS.map((length) => (
            <option key={length} value={length}>
              {t("common.minutes", { minutes: length })}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("place.room")}
        <select required value={form.room_id} onChange={(e) => set({ room_id: e.target.value })}>
          <option value="">{t("common.choose")}</option>
          {buildings.flatMap((building) =>
            building.rooms.map((room) => (
              <option key={room.id} value={room.id}>
                {building.name}, {room.name}
              </option>
            )),
          )}
        </select>
      </label>
      <button disabled={submit.busy}>{t("times.offer")}</button>
      <ErrorMessage error={submit.error} />
    </form>
  );
}
