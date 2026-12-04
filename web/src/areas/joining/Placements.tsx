/** The office changes or ends a placement from a date (finding 1 of the audit). */
import { useState } from "react";

import { joining, type EnrolmentPlace, type PlacementChange, type WeeklySlot } from "../../api/joining";
import type { Weekday } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, today } from "../../components/format";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { TeacherAndRoom, WeekdaySelect, type Setup } from "./ApplicationCard";
import { useWeeklyTime } from "./details";
import { TextField } from "./fields";

/** "Monday 15:00, Petr, Main, room 2". */
export function useSlotText() {
  const { t } = useI18n();
  return (slot: WeeklySlot) =>
    `${t(`weekday.${slot.weekday}`)} ${slot.start}, ${slot.teacher_name}, ${slot.building}, ${slot.room}`;
}

/** One current place of a family, and what is ahead of it. Read by parents too. */
export function PlaceSummary({ place }: { place: EnrolmentPlace }) {
  const { t, language } = useI18n();
  const weekly = useWeeklyTime();
  const slot = useSlotText();
  const date = (iso: string) => formatDate(iso, language);
  return (
    <>
      <p>{weekly(place)}</p>
      {place.from && place.previous && (
        <p>{t("place.changesFrom", { date: date(place.from), previous: slot(place.previous) })}</p>
      )}
      {place.end_date && (
        <p>
          <strong>{t("place.endsFrom", { date: date(place.end_date) })}</strong>
        </p>
      )}
    </>
  );
}

export function ChangeForm({
  name,
  setup,
  initial,
  onChange,
  group = false,
}: {
  name: string;
  /** A group's time: several families are told. */
  group?: boolean;
  setup: Setup;
  initial: { teacher_id: string; room_id: string; weekday: Weekday; start: string };
  onChange: (change: PlacementChange) => Promise<{ from: string }>;
}) {
  const { t, language } = useI18n();
  const { teacher_id, room_id, weekday, start } = initial;
  const [form, setForm] = useState<PlacementChange>({ from: today(), teacher_id, room_id, weekday, start });
  const [effective, setEffective] = useState<string | null>(null);
  const submit = useSubmit();
  const set = (change: Partial<PlacementChange>) => {
    submit.touched();
    setEffective(null);
    setForm({ ...form, ...change });
  };
  return (
    <form
      aria-label={t("placement.changeOf", { name })}
      onSubmit={submit.onSubmit(async () => {
        const question = t(group ? "placement.changeConfirm" : "placement.changeOneConfirm", {
          name,
          date: formatDate(form.from, language),
        });
        if (!window.confirm(question)) return;
        setEffective((await onChange(form)).from);
      })}
    >
      <p className="muted">{t("placement.changeHint")}</p>
      <TextField label={t("placement.from")} type="date" value={form.from} onChange={(from) => set({ from })} />
      <TeacherAndRoom
        setup={setup}
        teacher={form.teacher_id}
        room={form.room_id}
        onTeacher={(teacher_id) => set({ teacher_id })}
        onRoom={(room_id) => set({ room_id })}
      />
      <WeekdaySelect value={form.weekday} onChange={(weekday) => set({ weekday })} />
      <TextField label={t("place.time")} type="time" value={form.start} onChange={(start) => set({ start })} />
      <button disabled={submit.busy}>{t("placement.change")}</button>
      {effective && <p role="status">{t("placement.changed", { date: formatDate(effective, language) })}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}

function EndForm({ place, name, onChanged }: { place: EnrolmentPlace; name: string; onChanged: () => Promise<void> }) {
  const { t, language } = useI18n();
  const [from, setFrom] = useState(today());
  const [ended, setEnded] = useState<string | null>(null);
  const submit = useSubmit();
  return (
    <form
      aria-label={t("placement.endOf", { name })}
      onSubmit={submit.onSubmit(async () => {
        if (!window.confirm(t("placement.endConfirm", { name, date: formatDate(from, language) }))) return;
        setEnded((await joining.endEnrolment(place.id, from)).end_date);
        await onChanged();
      })}
    >
      <p className="muted">{t("placement.endHint")}</p>
      <TextField
        label={t("placement.endFrom")}
        type="date"
        value={from}
        onChange={(value) => {
          submit.touched();
          setEnded(null);
          setFrom(value);
        }}
      />
      <button className="secondary" disabled={submit.busy}>
        {t("placement.end")}
      </button>
      {ended && <p role="status">{t("placement.ended", { date: formatDate(ended, language) })}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}

export function OfficePlaces({
  places,
  setup,
  onChanged,
}: {
  places: EnrolmentPlace[];
  setup: Setup | null;
  onChanged: () => Promise<void>;
}) {
  const { t, language } = useI18n();
  return (
    <>
      <h2>{t("placement.title")}</h2>
      {places.length === 0 && <p className="muted">{t("placement.none")}</p>}
      {places.map((place) => {
        const course = language === "cs" ? place.course.name_cs : place.course.name_en;
        const name = `${place.student_name}: ${course}`;
        const term = t("years.term", { number: place.term.number });
        return (
          <section className="card" aria-label={`${name}, ${term}`} key={place.id}>
            <h3>
              {name}, {term}
            </h3>
            <PlaceSummary place={place} />
            {place.status === "active" && setup && (
              <>
                {place.group_id ? (
                  <p className="muted">{t("placement.groupHint")}</p>
                ) : (
                  <details>
                    <summary>{t("placement.change")}</summary>
                    <ChangeForm
                      name={name}
                      setup={setup}
                      initial={place}
                      onChange={async (change) => {
                        const answer = await joining.changeEnrolment(place.id, change);
                        await onChanged();
                        return answer;
                      }}
                    />
                  </details>
                )}
                <details>
                  <summary>{t("placement.end")}</summary>
                  <EndForm place={place} name={name} onChanged={onChanged} />
                </details>
              </>
            )}
          </section>
        );
      })}
    </>
  );
}
