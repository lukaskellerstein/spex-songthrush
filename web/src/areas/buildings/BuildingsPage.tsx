import { useState } from "react";

import { EQUIPMENT, school, WEEKDAYS, type Building, type Hours, type Room, type RoomData } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";

export function BuildingsPage() {
  const { t } = useI18n();
  const { data: buildings, error, reload } = useLoad(school.buildings);
  return (
    <>
      <h1>{t("buildings.title")}</h1>
      <ErrorMessage error={error} />
      {buildings === null && !error && <p>{t("app.loading")}</p>}
      {buildings?.length === 0 && <p className="muted">{t("buildings.empty")}</p>}
      {buildings?.map((building) => (
        <BuildingCard key={building.id} building={building} onChanged={reload} />
      ))}
      {buildings && <NewBuilding onSaved={reload} />}
    </>
  );
}

function NewBuilding({ onSaved }: { onSaved: () => Promise<void> }) {
  const { t } = useI18n();
  const [name, setName] = useState("");
  const submit = useSubmit();
  return (
    <form
      aria-labelledby="new-building"
      onSubmit={submit.onSubmit(async () => {
        await school.createBuilding(name);
        setName("");
        await onSaved();
      })}
    >
      <h2 id="new-building">{t("buildings.new")}</h2>
      <label>
        {t("buildings.name")}
        <input required value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <button disabled={submit.busy}>{t("buildings.create")}</button>
      <ErrorMessage error={submit.error} />
    </form>
  );
}

function BuildingCard({ building, onChanged }: { building: Building; onChanged: () => Promise<void> }) {
  const { t } = useI18n();
  /** The id of the room being edited, "new", or null. */
  const [room, setRoom] = useState<string | null>(null);
  const edited = building.rooms.find((r) => r.id === room);

  return (
    <section className="card" aria-labelledby={`building-${building.id}`}>
      <h2 id={`building-${building.id}`}>{building.name}</h2>
      <HoursForm building={building} onSaved={onChanged} />
      <h3>{t("rooms.title")}</h3>
      {building.rooms.length === 0 && <p className="muted">{t("rooms.empty")}</p>}
      {building.rooms.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>{t("rooms.name")}</th>
              <th>{t("rooms.capacity")}</th>
              <th>{t("rooms.equipment")}</th>
              <th>{t("accounts.actions")}</th>
            </tr>
          </thead>
          <tbody>
            {building.rooms.map((r) => (
              <tr key={r.id}>
                <td data-label={t("rooms.name")}>{r.name}</td>
                <td data-label={t("rooms.capacity")}>{r.capacity}</td>
                <td data-label={t("rooms.equipment")}>
                  {EQUIPMENT.filter((e) => r[e])
                    .map((e) => t(`equipment.${e}`))
                    .join(", ") || "–"}
                </td>
                <td className="actions">
                  <button type="button" aria-label={t("rooms.edit", { name: r.name })} onClick={() => setRoom(r.id)}>
                    {t("common.edit")}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {room === null ? (
        <button type="button" className="secondary" onClick={() => setRoom("new")}>
          {t("rooms.add")}
        </button>
      ) : (
        <RoomForm
          key={room}
          buildingId={building.id}
          room={edited}
          onClose={() => setRoom(null)}
          onSaved={async () => {
            await onChanged();
            setRoom(null);
          }}
        />
      )}
    </section>
  );
}

/** The building's name and opening hours; a weekday left empty is a closed day. */
function HoursForm({ building, onSaved }: { building: Building; onSaved: () => Promise<void> }) {
  const { t } = useI18n();
  const [name, setName] = useState(building.name);
  const [days, setDays] = useState(() =>
    WEEKDAYS.map((weekday) => {
      const found = building.hours.find((h) => h.weekday === weekday);
      return { weekday, opens: found?.opens ?? "", closes: found?.closes ?? "" };
    }),
  );
  const submit = useSubmit();

  const setDay = (index: number, change: Partial<Hours>) => {
    submit.touched();
    setDays(days.map((day, i) => (i === index ? { ...day, ...change } : day)));
  };

  return (
    <form
      aria-label={t("buildings.hoursOf", { name: building.name })}
      onSubmit={submit.onSubmit(async () => {
        await school.updateBuilding(building.id, { name, hours: days.filter((d) => d.opens || d.closes) });
        await onSaved();
      })}
    >
      <label>
        {t("buildings.name")}
        <input
          required
          value={name}
          onChange={(e) => {
            submit.touched();
            setName(e.target.value);
          }}
        />
      </label>
      <fieldset>
        <legend>{t("buildings.hours")}</legend>
        <p className="muted">{t("buildings.hoursHint")}</p>
        {days.map((day, index) => {
          const weekday = t(`weekday.${day.weekday}`);
          const used = Boolean(day.opens || day.closes);
          return (
            <div className="line" key={day.weekday}>
              <span>{weekday}</span>
              <input
                type="time"
                aria-label={t("buildings.opens", { day: weekday })}
                required={used}
                value={day.opens}
                onChange={(e) => setDay(index, { opens: e.target.value })}
              />
              <input
                type="time"
                aria-label={t("buildings.closes", { day: weekday })}
                required={used}
                value={day.closes}
                onChange={(e) => setDay(index, { closes: e.target.value })}
              />
            </div>
          );
        })}
      </fieldset>
      <button disabled={submit.busy}>{t("buildings.save")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}

function RoomForm({
  buildingId,
  room,
  onSaved,
  onClose,
}: {
  buildingId: string;
  room?: Room;
  onSaved: () => Promise<void>;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const [form, setForm] = useState({
    name: room?.name ?? "",
    capacity: String(room?.capacity ?? ""),
    piano: room?.piano ?? false,
    grand_piano: room?.grand_piano ?? false,
    drum_kit: room?.drum_kit ?? false,
    hall: room?.hall ?? false,
  });
  const submit = useSubmit();
  const id = `room-${room?.id ?? `new-${buildingId}`}`;

  return (
    <form
      aria-labelledby={id}
      onSubmit={submit.onSubmit(async () => {
        const data: RoomData = { ...form, capacity: Number(form.capacity) };
        if (room) await school.updateRoom(room.id, data);
        else await school.createRoom(buildingId, data);
        await onSaved();
      })}
    >
      <h3 id={id}>{room ? t("rooms.edit", { name: room.name }) : t("rooms.new")}</h3>
      <label>
        {t("rooms.name")}
        <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
      </label>
      <label>
        {t("rooms.capacity")}
        <input
          type="number"
          min={1}
          step={1}
          required
          value={form.capacity}
          onChange={(e) => setForm({ ...form, capacity: e.target.value })}
        />
      </label>
      {EQUIPMENT.map((item) => (
        <label className="check" key={item}>
          <input type="checkbox" checked={form[item]} onChange={(e) => setForm({ ...form, [item]: e.target.checked })} />
          {t(`equipment.${item}`)}
        </label>
      ))}
      <div className="actions">
        <button disabled={submit.busy}>{t("rooms.save")}</button>
        <button type="button" onClick={onClose}>
          {t("common.cancel")}
        </button>
      </div>
      <ErrorMessage error={submit.error} />
    </form>
  );
}
