/** A week of lessons: the office's with filters, a teacher's own. */
import { useCallback, useState } from "react";

import { lessons, type Filters } from "../../api/lessons";
import { school, WEEKDAYS, type Weekday } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { addDays, formatDate, mondayOf, today } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useI18n } from "../../i18n";
import { TextField } from "../joining/fields";
import { isUnmarked, LessonCard } from "./LessonCard";
import { AttentionList, TrialCard } from "./Trials";

/** 0 is Monday, as the API counts. */
const weekdayOf = (date: string) => (new Date(`${date}T00:00:00Z`).getUTCDay() + 6) % 7;

export function TimetablePage({ role }: { role: "office" | "teacher" }) {
  const { t, language } = useI18n();
  const [week, setWeek] = useState(() => mondayOf(today()));
  const [filters, setFilters] = useState<Filters>({});
  // Applied here to the week that was loaded, so they stay when the week changes.
  const [day, setDay] = useState<Weekday | null>(null);
  const [onlyUnmarked, setOnlyUnmarked] = useState(false);
  // On a phone the filters are behind a button (see styles.css).
  const [filtersShown, setFiltersShown] = useState(false);
  const load = useCallback(() => lessons.timetable(week, addDays(week, 6), filters), [week, filters]);
  const { data, error, reload } = useLoad(load);
  const loadTrials = useCallback(() => lessons.trials(week, addDays(week, 6), filters), [week, filters]);
  const trials = useLoad(loadTrials);
  const loadUnmarked = useCallback(() => lessons.unmarked(filters), [filters]);
  const unmarked = useLoad(loadUnmarked);
  const changed = async () => {
    await Promise.all([reload(), unmarked.reload()]);
  };
  // Lessons and trials of a day together, by the time they start.
  const entries = [
    ...(data ?? []).map((lesson) => ({ date: lesson.date, start: lesson.start, lesson, trial: undefined })),
    ...(trials.data ?? []).map((trial) => ({ date: trial.date, start: trial.start, lesson: undefined, trial })),
  ]
    .filter((entry) => day === null || weekdayOf(entry.date) === day)
    .filter((entry) => !onlyUnmarked || (entry.lesson !== undefined && isUnmarked(entry.lesson)))
    .sort((a, b) => a.date.localeCompare(b.date) || a.start.localeCompare(b.start));
  const days = [...new Set(entries.map((entry) => entry.date))];
  const chosen = [day !== null, onlyUnmarked, filters.teacher_id, filters.building_id, filters.room_id].filter(
    Boolean,
  ).length;
  const loaded = data !== null && (trials.data !== null || trials.error !== null);
  return (
    <>
      <h1>{t("timetable.title")}</h1>
      <div className="actions">
        <button type="button" onClick={() => setWeek(addDays(week, -7))}>
          {t("timetable.previous")}
        </button>
        <button type="button" onClick={() => setWeek(addDays(week, 7))}>
          {t("timetable.next")}
        </button>
      </div>
      <div className="narrow week">
        <TextField
          label={t("timetable.week")}
          type="date"
          value={week}
          onChange={(value) => value && setWeek(mondayOf(value))}
        />
      </div>
      <button
        type="button"
        className="secondary filters-toggle"
        aria-expanded={filtersShown}
        aria-controls="filters"
        onClick={() => setFiltersShown(!filtersShown)}
      >
        {t("timetable.filters")}
        {chosen > 0 && ` (${chosen})`}
      </button>
      <div id="filters" className={filtersShown ? "columns filters open" : "columns filters"}>
        <label>
          {t("timetable.day")}
          <select
            value={day ?? ""}
            onChange={(e) => setDay(e.target.value === "" ? null : (Number(e.target.value) as Weekday))}
          >
            <option value="">{t("timetable.allDays")}</option>
            {WEEKDAYS.map((one) => (
              <option key={one} value={one}>
                {t(`weekday.${one}`)}
              </option>
            ))}
          </select>
        </label>
        {role === "office" && <OfficeFilters value={filters} onChange={setFilters} />}
        <label className="check">
          <input type="checkbox" checked={onlyUnmarked} onChange={(e) => setOnlyUnmarked(e.target.checked)} />
          {t("timetable.onlyUnmarked")}
        </label>
      </div>
      {role === "office" && <AttentionList />}
      {!!unmarked.data?.total && (
        <section className="card" aria-label={t("unmarked.title")}>
          <details>
            <summary className="error">
              {t("unmarked.title")} ({unmarked.data.total})
            </summary>
            <p className="muted">{t("unmarked.hint")}</p>
            <div className="actions">
              {unmarked.data.weeks.map((one) => (
                <button
                  key={one.week}
                  type="button"
                  className="secondary"
                  aria-pressed={onlyUnmarked && week === one.week}
                  onClick={() => {
                    setWeek(one.week);
                    setOnlyUnmarked(true);
                    setDay(null);
                  }}
                >
                  {formatDate(one.week, language)} – {formatDate(addDays(one.week, 6), language)} ({one.count})
                </button>
              ))}
            </div>
          </details>
        </section>
      )}
      <ErrorMessage error={error ?? trials.error ?? unmarked.error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {loaded && entries.length === 0 && (
        <p className="muted">
          {t(
            onlyUnmarked
              ? "timetable.emptyUnmarked"
              : day !== null
                ? "timetable.emptyDay"
                : "timetable.empty",
          )}
        </p>
      )}
      {days.map((date) => (
        <div key={date}>
          <h2>{formatDate(date, language)}</h2>
          {entries
            .filter((entry) => entry.date === date)
            .map(({ lesson, trial }) =>
              lesson ? (
                <LessonCard
                  // A cancelled or restored lesson gets a fresh form.
                  key={`${lesson.id} ${lesson.status}`}
                  lesson={lesson}
                  role={role}
                  onChanged={changed}
                />
              ) : (
                <TrialCard key={trial.id} trial={trial} />
              ),
            )}
        </div>
      ))}
    </>
  );
}

function OfficeFilters({ value, onChange }: { value: Filters; onChange: (value: Filters) => void }) {
  const { t } = useI18n();
  const teachers = useLoad(school.teachers);
  const buildings = useLoad(school.buildings);
  const rooms = (buildings.data ?? [])
    .filter((b) => !value.building_id || b.id === value.building_id)
    .flatMap((b) => b.rooms.map((room) => ({ id: room.id, label: `${b.name}, ${room.name}` })));
  return (
    <>
      <label>
        {t("place.teacher")}
        <select value={value.teacher_id ?? ""} onChange={(e) => onChange({ ...value, teacher_id: e.target.value })}>
          <option value="">{t("timetable.allTeachers")}</option>
          {teachers.data?.map((teacher) => (
            <option key={teacher.id} value={teacher.id}>
              {teacher.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("timetable.building")}
        <select
          value={value.building_id ?? ""}
          onChange={(e) => onChange({ ...value, building_id: e.target.value, room_id: "" })}
        >
          <option value="">{t("timetable.allBuildings")}</option>
          {buildings.data?.map((building) => (
            <option key={building.id} value={building.id}>
              {building.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("place.room")}
        <select value={value.room_id ?? ""} onChange={(e) => onChange({ ...value, room_id: e.target.value })}>
          <option value="">{t("timetable.allRooms")}</option>
          {rooms.map((room) => (
            <option key={room.id} value={room.id}>
              {room.label}
            </option>
          ))}
        </select>
      </label>
      <ErrorMessage error={teachers.error ?? buildings.error} />
    </>
  );
}
