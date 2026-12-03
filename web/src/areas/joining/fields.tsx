/** Form pieces and descriptions that the public, family and office screens share. */
import type { Contacts, CourseBrief, Wishes } from "../../api/joining";
import { LENGTHS, WEEKDAYS, type Instrument, type Weekday } from "../../api/school";
import { useI18n } from "../../i18n";

export function useCourseName() {
  const { t, language } = useI18n();
  return (course: CourseBrief | null, instrument?: Instrument | null) =>
    course ? (language === "cs" ? course.name_cs : course.name_en) : t(`instrument.${instrument!}`);
}

export function TextField({
  label,
  value,
  onChange,
  type = "text",
  required = true,
  autoComplete,
  maxLength = 200,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: "text" | "email" | "tel" | "date" | "time" | "number" | "search" | "password";
  required?: boolean;
  autoComplete?: string;
  maxLength?: number;
}) {
  return (
    <label>
      {label}
      <input
        type={type}
        required={required}
        autoComplete={autoComplete}
        maxLength={maxLength}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}

export function Check({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="check">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  );
}

export const emptyContacts: Contacts = { parent_name: "", email: "", phone: "", language: "cs", address: "" };

export function ContactFields<T extends Contacts>({
  value,
  onChange,
  language = true,
}: {
  value: T;
  onChange: (value: T) => void;
  /** Off on the public form, where the page's language is the family's. */
  language?: boolean;
}) {
  const { t } = useI18n();
  const set = (change: Partial<Contacts>) => onChange({ ...value, ...change });
  return (
    <>
      <TextField
        label={t("contacts.parentName")}
        value={value.parent_name}
        autoComplete="name"
        onChange={(parent_name) => set({ parent_name })}
      />
      <TextField
        label={t("signin.email")}
        type="email"
        value={value.email}
        autoComplete="email"
        onChange={(email) => set({ email })}
      />
      <TextField
        label={t("contacts.phone")}
        type="tel"
        value={value.phone}
        autoComplete="tel"
        maxLength={50}
        onChange={(phone) => set({ phone })}
      />
      <TextField
        label={t("contacts.address")}
        required={false}
        value={value.address}
        autoComplete="street-address"
        maxLength={300}
        onChange={(address) => set({ address })}
      />
      {language && (
        <label>
          {t("contacts.language")}
          <select value={value.language} onChange={(e) => set({ language: e.target.value as Contacts["language"] })}>
            <option value="cs">Čeština</option>
            <option value="en">English</option>
          </select>
        </label>
      )}
    </>
  );
}

/** "instrument:violin" or "course:<id>"; empty until chosen. */
export type WishForm = { target: string; minutes: string; days: Weekday[]; times: string; experience: string };

export const emptyWishes: WishForm = { target: "", minutes: "", days: [], times: "", experience: "" };

export function wishes(form: WishForm): Wishes {
  const [kind, id] = form.target.split(":");
  return {
    instrument: kind === "instrument" ? (id as Instrument) : null,
    course_id: kind === "course" ? id : null,
    minutes: kind === "instrument" && form.minutes ? Number(form.minutes) : null,
    days: [...form.days].sort(),
    times: form.times,
    experience: form.experience,
  };
}

export function WishFields({
  value,
  onChange,
  instruments,
  courses,
}: {
  value: WishForm;
  onChange: (value: WishForm) => void;
  instruments: readonly Instrument[];
  courses: CourseBrief[];
}) {
  const { t } = useI18n();
  const courseName = useCourseName();
  const set = (change: Partial<WishForm>) => onChange({ ...value, ...change });
  return (
    <>
      <label>
        {t("wishes.target")}
        <select required value={value.target} onChange={(e) => set({ target: e.target.value })}>
          <option value="">{t("common.choose")}</option>
          <optgroup label={t("courses.individual")}>
            {instruments.map((instrument) => (
              <option key={instrument} value={`instrument:${instrument}`}>
                {t(`instrument.${instrument}`)}
              </option>
            ))}
          </optgroup>
          <optgroup label={t("courses.groups")}>
            {courses.map((course) => (
              <option key={course.id} value={`course:${course.id}`}>
                {courseName(course)}
              </option>
            ))}
          </optgroup>
        </select>
      </label>
      {value.target.startsWith("instrument:") && (
        <label>
          {t("wishes.minutes")}
          <select value={value.minutes} onChange={(e) => set({ minutes: e.target.value })}>
            <option value="">{t("wishes.anyLength")}</option>
            {LENGTHS.map((length) => (
              <option key={length} value={length}>
                {t("common.minutes", { minutes: length })}
              </option>
            ))}
          </select>
        </label>
      )}
      <fieldset>
        <legend>{t("wishes.days")}</legend>
        {WEEKDAYS.slice(0, 6).map((day) => (
          <Check
            key={day}
            label={t(`weekday.${day}`)}
            checked={value.days.includes(day)}
            onChange={(on) => set({ days: on ? [...value.days, day] : value.days.filter((d) => d !== day) })}
          />
        ))}
      </fieldset>
      <TextField
        label={t("wishes.times")}
        required={false}
        maxLength={1000}
        value={value.times}
        onChange={(times) => set({ times })}
      />
      <label>
        {t("wishes.experience")}
        <textarea maxLength={1000} value={value.experience} onChange={(e) => set({ experience: e.target.value })} />
      </label>
    </>
  );
}
