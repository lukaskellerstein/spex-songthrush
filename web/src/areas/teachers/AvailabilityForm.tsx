import { useRef, useState } from "react";

import { school, WEEKDAYS, type Building, type Teacher, type Weekday } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";

/** A teacher's whole availability, saved at once; used by the teacher and by the office. */
export function AvailabilityForm({
  teacher,
  buildings,
  onSaved,
}: {
  teacher: Teacher;
  buildings: Building[];
  onSaved: () => Promise<void>;
}) {
  const { t } = useI18n();
  const nextKey = useRef(teacher.availability.length);
  const [rows, setRows] = useState(() =>
    teacher.availability.map((slot, key) => ({ ...slot, key, stored: true })),
  );
  const submit = useSubmit();
  type Row = (typeof rows)[number];

  const change = (key: number, values: Partial<Row>) => {
    submit.touched();
    // A changed row is no longer what the server marked.
    setRows(rows.map((row) => (row.key === key ? { ...row, ...values, outside_hours: false } : row)));
  };

  function add() {
    submit.touched();
    setRows([
      ...rows,
      {
        key: nextKey.current++,
        stored: false,
        outside_hours: false,
        building_id: buildings[0].id,
        weekday: buildings[0].hours[0]?.weekday ?? 0,
        from: "",
        to: "",
      },
    ]);
  }

  function remove(row: Row) {
    if (row.stored && !window.confirm(t("availability.removeConfirm"))) return;
    submit.touched();
    setRows(rows.filter((r) => r.key !== row.key));
  }

  const hours = (buildingId: string, weekday: Weekday) => {
    const found = buildings.find((b) => b.id === buildingId)?.hours.find((h) => h.weekday === weekday);
    return found ? t("availability.open", { opens: found.opens, closes: found.closes }) : t("availability.closed");
  };

  return (
    <form
      className="wide"
      aria-label={t("availability.of", { name: teacher.name })}
      onSubmit={submit.onSubmit(async () => {
        await school.setAvailability(
          teacher.id,
          rows.map(({ building_id, weekday, from, to }) => ({ building_id, weekday, from, to })),
        );
        await onSaved();
        // Saved, so now stored and inside the opening hours.
        setRows((current) => current.map((row) => ({ ...row, stored: true, outside_hours: false })));
      })}
    >
      {buildings.length === 0 && <p className="muted">{t("availability.noBuildings")}</p>}
      {buildings.length > 0 && rows.length === 0 && <p className="muted">{t("availability.empty")}</p>}
      {rows.map((row, index) => (
        <fieldset key={row.key}>
          <legend>{t("availability.entry", { number: index + 1 })}</legend>
          <label>
            {t("availability.building")}
            <select value={row.building_id} onChange={(e) => change(row.key, { building_id: e.target.value })}>
              {buildings.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("availability.weekday")}
            <select value={row.weekday} onChange={(e) => change(row.key, { weekday: Number(e.target.value) as Weekday })}>
              {WEEKDAYS.map((day) => (
                <option key={day} value={day}>
                  {t(`weekday.${day}`)}
                </option>
              ))}
            </select>
          </label>
          <p className="muted">{hours(row.building_id, row.weekday)}</p>
          <label>
            {t("common.from")}
            <input type="time" required value={row.from} onChange={(e) => change(row.key, { from: e.target.value })} />
          </label>
          <label>
            {t("common.to")}
            <input type="time" required value={row.to} onChange={(e) => change(row.key, { to: e.target.value })} />
          </label>
          {row.outside_hours && <p className="error">{t("availability.outside")}</p>}
          <button type="button" className="secondary" onClick={() => remove(row)}>
            {t("availability.remove")}
          </button>
        </fieldset>
      ))}
      <div className="actions">
        <button type="button" disabled={buildings.length === 0} onClick={add}>
          {t("availability.add")}
        </button>
        <button disabled={submit.busy}>{t("availability.save")}</button>
      </div>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}
