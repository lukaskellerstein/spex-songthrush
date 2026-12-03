import { useState } from "react";

import { school, type Break, type DateRange, type Year } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";

export function YearPage() {
  const { t } = useI18n();
  const { data: years, error, reload } = useLoad(school.years);
  return (
    <>
      <h1>{t("years.title")}</h1>
      <ErrorMessage error={error} />
      {years === null && !error && <p>{t("app.loading")}</p>}
      {years?.length === 0 && <p className="muted">{t("years.empty")}</p>}
      {years?.map((year) => (
        <YearCard key={year.id} year={year} onChanged={reload} />
      ))}
      {years && <YearForm onSaved={reload} />}
    </>
  );
}

function YearCard({ year, onChanged }: { year: Year; onChanged: () => Promise<void> }) {
  const { t, language } = useI18n();
  const [editing, setEditing] = useState(false);
  const removal = useSubmit();
  const date = (iso: string) => formatDate(iso, language);
  const range = (r: DateRange) => (r.start === r.end ? date(r.start) : `${date(r.start)} – ${date(r.end)}`);

  function remove(item: Break) {
    if (!window.confirm(t("years.breakDeleteConfirm", { name: item.name }))) return;
    removal.run(async () => {
      await school.deleteBreak(year.id, item.id);
      await onChanged();
    });
  }

  return (
    <section className="card" aria-labelledby={`year-${year.id}`}>
      <h2 id={`year-${year.id}`}>{year.name}</h2>
      {year.terms.map((term) => (
        <div key={term.id}>
          <h3>{t("years.term", { number: term.number })}</h3>
          <p>{range(term)}</p>
          <details>
            <summary>{t("years.teachingDates", { count: term.teaching_dates.length })}</summary>
            <ul className="dates" aria-label={t("years.termDates", { number: term.number })}>
              {term.teaching_dates.map((day) => (
                <li key={day}>{date(day)}</li>
              ))}
            </ul>
          </details>
          {term.holidays.length > 0 && (
            <p className="muted">
              {t("years.holidays")}: {term.holidays.map(date).join(", ")}
            </p>
          )}
        </div>
      ))}
      <h3>{t("years.breaks")}</h3>
      {year.breaks.length === 0 && <p className="muted">{t("years.noBreaks")}</p>}
      <ul className="rows">
        {year.breaks.map((item) => (
          <li key={item.id}>
            <span>
              {item.name}: {range(item)}
            </span>
            <button
              type="button"
              className="secondary"
              aria-label={t("years.breakDelete", { name: item.name })}
              disabled={removal.busy}
              onClick={() => remove(item)}
            >
              {t("common.delete")}
            </button>
          </li>
        ))}
      </ul>
      <ErrorMessage error={removal.error} />
      <BreakForm yearId={year.id} onSaved={onChanged} />
      {editing ? (
        <YearForm
          year={year}
          onSaved={async () => {
            await onChanged();
            setEditing(false);
          }}
          onClose={() => setEditing(false)}
        />
      ) : (
        <button type="button" className="secondary" onClick={() => setEditing(true)}>
          {t("years.edit")}
        </button>
      )}
    </section>
  );
}

function BreakForm({ yearId, onSaved }: { yearId: string; onSaved: () => Promise<void> }) {
  const { t } = useI18n();
  const empty = { name: "", start: "", end: "" };
  const [form, setForm] = useState(empty);
  const submit = useSubmit();
  return (
    <form
      aria-labelledby={`break-${yearId}`}
      onSubmit={submit.onSubmit(async () => {
        await school.addBreak(yearId, form);
        setForm(empty);
        await onSaved();
      })}
    >
      <h3 id={`break-${yearId}`}>{t("years.newBreak")}</h3>
      <label>
        {t("years.breakName")}
        <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
      </label>
      <label>
        {t("common.from")}
        <input type="date" required value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} />
      </label>
      <label>
        {t("common.to")}
        <input type="date" required value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} />
      </label>
      <button disabled={submit.busy}>{t("years.addBreak")}</button>
      <ErrorMessage error={submit.error} />
    </form>
  );
}

function YearForm({ year, onSaved, onClose }: { year?: Year; onSaved: () => Promise<void>; onClose?: () => void }) {
  const { t } = useI18n();
  const empty = {
    name: "",
    terms: [
      { start: "", end: "" },
      { start: "", end: "" },
    ],
  };
  const [form, setForm] = useState(
    year ? { name: year.name, terms: year.terms.map(({ start, end }) => ({ start, end })) } : empty,
  );
  const submit = useSubmit();
  const id = `year-form-${year?.id ?? "new"}`;

  const setTerm = (index: number, change: Partial<DateRange>) =>
    setForm({ ...form, terms: form.terms.map((term, i) => (i === index ? { ...term, ...change } : term)) });

  return (
    <form
      aria-labelledby={id}
      onSubmit={submit.onSubmit(async () => {
        if (year) await school.updateYear(year.id, form);
        else {
          await school.createYear(form);
          setForm(empty);
        }
        await onSaved();
      })}
    >
      <h2 id={id}>{year ? t("years.edit") : t("years.new")}</h2>
      <label>
        {t("years.name")}
        <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
      </label>
      {form.terms.map((term, index) => (
        <fieldset key={index}>
          <legend>{t("years.term", { number: index + 1 })}</legend>
          <label>
            {t("common.from")}
            <input type="date" required value={term.start} onChange={(e) => setTerm(index, { start: e.target.value })} />
          </label>
          <label>
            {t("common.to")}
            <input type="date" required value={term.end} onChange={(e) => setTerm(index, { end: e.target.value })} />
          </label>
        </fieldset>
      ))}
      <div className="actions">
        <button disabled={submit.busy}>{year ? t("common.save") : t("years.create")}</button>
        {onClose && (
          <button type="button" onClick={onClose}>
            {t("common.cancel")}
          </button>
        )}
      </div>
      <ErrorMessage error={submit.error} />
    </form>
  );
}
