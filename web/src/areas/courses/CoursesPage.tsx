import { useCallback, useState } from "react";

import { INSTRUMENTS, LENGTHS, school, type Course, type Prices, type Year } from "../../api/school";
import { useSession } from "../../auth/session";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatMoney } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";

/** Prices per school year (only the director changes them) and the group courses. */
export function CoursesPage() {
  const { t, language } = useI18n();
  const years = useLoad(school.years);
  const courses = useLoad(school.courses);
  const [chosen, setChosen] = useState("");
  // The newest year unless another is chosen.
  const year = years.data?.find((y) => y.id === chosen) ?? years.data?.at(-1);
  const groups = courses.data?.filter((c) => c.kind === "group") ?? [];

  return (
    <>
      <h1>{t("courses.title")}</h1>
      <ErrorMessage error={years.error ?? courses.error} />
      {(years.data === null || courses.data === null) && !years.error && !courses.error && <p>{t("app.loading")}</p>}
      <h2>{t("prices.title")}</h2>
      {years.data?.length === 0 && <p className="muted">{t("prices.noYear")}</p>}
      {years.data && year && courses.data && (
        <>
          <label className="narrow">
            {t("prices.year")}
            <select value={year.id} onChange={(e) => setChosen(e.target.value)}>
              {years.data.map((y) => (
                <option key={y.id} value={y.id}>
                  {y.name}
                </option>
              ))}
            </select>
          </label>
          <YearPrices key={year.id} year={year} groups={groups} />
        </>
      )}
      <h2>{t("courses.individual")}</h2>
      <p>
        {t("courses.individualHint", {
          instruments: INSTRUMENTS.map((i) => t(`instrument.${i}`)).join(", "),
        })}
      </p>
      <h2>{t("courses.groups")}</h2>
      {groups.map((course) => (
        <details className="card" key={course.id}>
          <summary>
            {language === "cs" ? course.name_cs : course.name_en} · {t("courses.summary", {
              minutes: course.minutes,
              size: course.size_limit ?? t("common.notSet"),
              ages:
                course.min_age === null && course.max_age === null
                  ? t("common.notSet")
                  : `${course.min_age ?? ""}–${course.max_age ?? ""}`,
            })}
          </summary>
          <GroupForm course={course} onSaved={courses.reload} />
        </details>
      ))}
    </>
  );
}

function YearPrices({ year, groups }: { year: Year; groups: Course[] }) {
  const load = useCallback(() => school.prices(year.id), [year.id]);
  const { data, error, reload } = useLoad(load);
  const { t } = useI18n();
  /** Counts copies, so that the form starts again from what was copied. */
  const [copies, setCopies] = useState(0);
  return (
    <>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data && (
        <PriceForm
          key={copies}
          year={year}
          groups={groups}
          prices={data}
          copied={copies > 0}
          onCopied={async () => {
            await reload();
            setCopies((n) => n + 1);
          }}
          onSaved={reload}
        />
      )}
    </>
  );
}

const text = (amount: number | null | undefined) => (amount == null ? "" : String(amount));
const amount = (value: string) => (value === "" ? null : Number(value));

function PriceForm({
  year,
  groups,
  prices,
  copied,
  onSaved,
  onCopied,
}: {
  year: Year;
  groups: Course[];
  prices: Prices;
  copied: boolean;
  onSaved: () => Promise<void>;
  onCopied: () => Promise<void>;
}) {
  const { t, language } = useI18n();
  const { user } = useSession();
  const director = user?.role === "director";
  const lines = [
    ...LENGTHS.map((length) => ({
      key: length as string,
      label: t("prices.individual", { minutes: length }),
      value: prices.individual[length],
    })),
    ...groups.map((course) => ({
      key: course.id,
      label: language === "cs" ? course.name_cs : course.name_en,
      value: prices.groups[course.id],
    })),
  ];
  const [form, setForm] = useState<Record<string, string>>(() =>
    Object.fromEntries(lines.map((line) => [line.key, text(line.value)])),
  );
  const saving = useSubmit();
  const copying = useSubmit();
  /** True after a copy, until the form is edited or saved. */
  const [showCopied, setShowCopied] = useState(copied);

  if (!director) {
    return (
      <>
        <p className="muted">{t("prices.directorOnly")}</p>
        <table aria-label={t("prices.of", { year: year.name })}>
          <tbody>
            {lines.map((line) => (
              <tr key={line.key}>
                <td>{line.label}</td>
                <td>{line.value == null ? t("common.notSet") : formatMoney(line.value, language)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </>
    );
  }

  function copy() {
    if (!window.confirm(t("prices.copyConfirm", { year: year.name }))) return;
    saving.touched();
    copying.run(async () => {
      await school.copyPrices(year.id);
      await onCopied();
    });
  }

  return (
    <form
      aria-label={t("prices.of", { year: year.name })}
      onSubmit={saving.onSubmit(async () => {
        copying.touched();
        setShowCopied(false);
        await school.setPrices(year.id, {
          individual: {
            "30": amount(form["30"]),
            "45": amount(form["45"]),
            "60": amount(form["60"]),
          },
          groups: Object.fromEntries(groups.map((c) => [c.id, amount(form[c.id] ?? "")])),
        });
        await onSaved();
      })}
    >
      <p className="muted">{t("prices.hint")}</p>
      {lines.map((line) => (
        <label key={line.key}>
          {line.label}
          <input
            type="number"
            min={1}
            step={1}
            inputMode="numeric"
            value={form[line.key] ?? ""}
            onChange={(e) => {
              saving.touched();
              copying.touched();
              setShowCopied(false);
              setForm({ ...form, [line.key]: e.target.value });
            }}
          />
        </label>
      ))}
      <div className="actions">
        <button disabled={saving.busy || copying.busy}>{t("prices.save")}</button>
        <button type="button" disabled={saving.busy || copying.busy} onClick={copy}>
          {t("prices.copy")}
        </button>
      </div>
      {saving.done && <p role="status">{t("common.saved")}</p>}
      {showCopied && !copying.error && <p role="status">{t("prices.copied")}</p>}
      <ErrorMessage error={saving.error ?? copying.error} />
    </form>
  );
}

function GroupForm({ course, onSaved }: { course: Course; onSaved: () => Promise<void> }) {
  const { t, language } = useI18n();
  const [form, setForm] = useState({
    name_cs: course.name_cs,
    name_en: course.name_en,
    minutes: String(course.minutes),
    size_limit: text(course.size_limit),
    min_age: text(course.min_age),
    max_age: text(course.max_age),
  });
  const submit = useSubmit();
  const numbers = [
    { key: "minutes", label: "courses.minutes", min: 1, required: true },
    { key: "size_limit", label: "courses.sizeLimit", min: 1, required: false },
    { key: "min_age", label: "courses.minAge", min: 0, required: false },
    { key: "max_age", label: "courses.maxAge", min: 0, required: false },
  ] as const;
  const change = (key: keyof typeof form, value: string) => {
    submit.touched();
    setForm({ ...form, [key]: value });
  };

  return (
    <form
      aria-label={language === "cs" ? course.name_cs : course.name_en}
      onSubmit={submit.onSubmit(async () => {
        await school.updateCourse(course.id, {
          name_cs: form.name_cs,
          name_en: form.name_en,
          minutes: Number(form.minutes),
          size_limit: amount(form.size_limit),
          min_age: amount(form.min_age),
          max_age: amount(form.max_age),
        });
        await onSaved();
      })}
    >
      <label>
        {t("courses.nameCs")}
        <input required value={form.name_cs} onChange={(e) => change("name_cs", e.target.value)} />
      </label>
      <label>
        {t("courses.nameEn")}
        <input required value={form.name_en} onChange={(e) => change("name_en", e.target.value)} />
      </label>
      {numbers.map((field) => (
        <label key={field.key}>
          {t(field.label)}
          <input
            type="number"
            min={field.min}
            step={1}
            required={field.required}
            value={form[field.key]}
            onChange={(e) => change(field.key, e.target.value)}
          />
        </label>
      ))}
      <button disabled={submit.busy}>{t("courses.save")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}
