/** A week of lessons: the office's with filters, a teacher's own. */
import { useCallback, useState } from "react";

import { lessons, type Filters } from "../../api/lessons";
import { school } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { addDays, formatDate, mondayOf, today } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useI18n } from "../../i18n";
import { TextField } from "../joining/fields";
import { LessonCard } from "./LessonCard";
import { AttentionList, TrialCard } from "./Trials";

export function TimetablePage({ role }: { role: "office" | "teacher" }) {
  const { t, language } = useI18n();
  const [week, setWeek] = useState(() => mondayOf(today()));
  const [filters, setFilters] = useState<Filters>({});
  const load = useCallback(() => lessons.timetable(week, addDays(week, 6), filters), [week, filters]);
  const { data, error, reload } = useLoad(load);
  const loadTrials = useCallback(() => lessons.trials(week, addDays(week, 6), filters), [week, filters]);
  const trials = useLoad(loadTrials);
  // Lessons and trials of a day together, by the time they start.
  const entries = [
    ...(data ?? []).map((lesson) => ({ date: lesson.date, start: lesson.start, lesson, trial: undefined })),
    ...(trials.data ?? []).map((trial) => ({ date: trial.date, start: trial.start, lesson: undefined, trial })),
  ].sort((a, b) => a.date.localeCompare(b.date) || a.start.localeCompare(b.start));
  const days = [...new Set(entries.map((entry) => entry.date))];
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
      <div className="narrow">
        <TextField
          label={t("timetable.week")}
          type="date"
          value={week}
          onChange={(value) => value && setWeek(mondayOf(value))}
        />
      </div>
      {role === "office" && <OfficeFilters value={filters} onChange={setFilters} />}
      {role === "office" && <AttentionList />}
      <ErrorMessage error={error ?? trials.error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data?.length === 0 && entries.length === 0 && <p className="muted">{t("timetable.empty")}</p>}
      {days.map((day) => (
        <div key={day}>
          <h2>{formatDate(day, language)}</h2>
          {entries
            .filter((entry) => entry.date === day)
            .map(({ lesson, trial }) =>
              lesson ? (
                <LessonCard
                  // A cancelled or restored lesson gets a fresh form.
                  key={`${lesson.id} ${lesson.status}`}
                  lesson={lesson}
                  role={role}
                  onChanged={reload}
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
    <div className="columns">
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
    </div>
  );
}
