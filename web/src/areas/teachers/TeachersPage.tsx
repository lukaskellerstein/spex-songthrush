import { useState } from "react";

import { INSTRUMENTS, school, type Building, type Instrument, type Teacher } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { AvailabilityForm } from "./AvailabilityForm";

/** The office's list of teachers: instruments and availability. */
export function TeachersPage() {
  const { t } = useI18n();
  const teachers = useLoad(school.teachers);
  const buildings = useLoad(school.buildings);
  const error = teachers.error ?? buildings.error;
  return (
    <>
      <h1>{t("teachers.title")}</h1>
      <ErrorMessage error={error} />
      {(teachers.data === null || buildings.data === null) && !error && <p>{t("app.loading")}</p>}
      {teachers.data?.length === 0 && <p className="muted">{t("teachers.empty")}</p>}
      {buildings.data &&
        teachers.data?.map((teacher) => (
          <TeacherCard key={teacher.id} teacher={teacher} buildings={buildings.data!} onChanged={teachers.reload} />
        ))}
    </>
  );
}

function TeacherCard({
  teacher,
  buildings,
  onChanged,
}: {
  teacher: Teacher;
  buildings: Building[];
  onChanged: () => Promise<void>;
}) {
  const { t } = useI18n();
  const outside = teacher.availability.some((slot) => slot.outside_hours);
  return (
    <details className="card">
      <summary>
        <strong>{teacher.name}</strong> ({teacher.email}) · {t(teacher.active ? "teachers.active" : "teachers.inactive")} ·{" "}
        {teacher.instruments.map((i) => t(`instrument.${i}`)).join(", ") || t("teachers.noInstruments")}
        {outside && <span className="error"> · {t("availability.outside")}</span>}
      </summary>
      <InstrumentsForm teacher={teacher} onSaved={onChanged} />
      <h3>{t("availability.title")}</h3>
      <AvailabilityForm teacher={teacher} buildings={buildings} onSaved={onChanged} />
    </details>
  );
}

function InstrumentsForm({ teacher, onSaved }: { teacher: Teacher; onSaved: () => Promise<void> }) {
  const { t } = useI18n();
  const [chosen, setChosen] = useState<Instrument[]>(teacher.instruments);
  const submit = useSubmit();
  return (
    <form
      aria-label={t("teachers.instrumentsOf", { name: teacher.name })}
      onSubmit={submit.onSubmit(async () => {
        await school.setInstruments(teacher.id, chosen);
        await onSaved();
      })}
    >
      <fieldset>
        <legend>{t("teachers.instruments")}</legend>
        {INSTRUMENTS.map((instrument) => (
          <label className="check" key={instrument}>
            <input
              type="checkbox"
              checked={chosen.includes(instrument)}
              onChange={(e) => {
                submit.touched();
                setChosen(e.target.checked ? [...chosen, instrument] : chosen.filter((i) => i !== instrument));
              }}
            />
            {t(`instrument.${instrument}`)}
          </label>
        ))}
      </fieldset>
      <button disabled={submit.busy}>{t("teachers.saveInstruments")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}
