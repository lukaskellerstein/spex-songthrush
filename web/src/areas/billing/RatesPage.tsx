/** Rent and deposit, and teachers' hourly rates: the director edits, the office reads. */
import { useState } from "react";

import { billing, type RentalPrices, type TeacherRates } from "../../api/billing";
import { useSession } from "../../auth/session";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, formatMoney, today } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { TextField } from "../joining/fields";

export function RatesPage() {
  const { t } = useI18n();
  const { user } = useSession();
  const director = user?.role === "director";
  const prices = useLoad(billing.rentalPrices);
  const teachers = useLoad(billing.teacherRates);
  const error = prices.error ?? teachers.error;
  return (
    <>
      <h1>{t("rates.title")}</h1>
      {!director && <p className="muted">{t("rates.directorOnly")}</p>}
      <ErrorMessage error={error} />
      {(prices.data === null || teachers.data === null) && !error && <p>{t("app.loading")}</p>}
      <h2>{t("rates.prices")}</h2>
      {prices.data && <Prices prices={prices.data} director={director} onSaved={prices.reload} />}
      <h2>{t("rates.teachers")}</h2>
      {teachers.data?.length === 0 && <p className="muted">{t("rates.noTeachers")}</p>}
      {teachers.data?.map((teacher) => (
        <Teacher key={teacher.teacher_id} teacher={teacher} director={director} onSaved={teachers.reload} />
      ))}
    </>
  );
}

function Amount({ label, value, min, onChange }: { label: string; value: string; min: number; onChange: (value: string) => void }) {
  return (
    <label>
      {label}
      <input
        type="number"
        required
        min={min}
        step={1}
        inputMode="numeric"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}

function Prices({ prices, director, onSaved }: { prices: RentalPrices; director: boolean; onSaved: () => Promise<void> }) {
  const { t, language } = useI18n();
  const [form, setForm] = useState({ rent: String(prices.rent), deposit: String(prices.deposit) });
  const submit = useSubmit();
  const set = (change: Partial<typeof form>) => {
    submit.touched();
    setForm({ ...form, ...change });
  };
  if (!director)
    return (
      <ul>
        <li>
          {t("rates.rent")}: {formatMoney(prices.rent, language)}
        </li>
        <li>
          {t("rates.deposit")}: {formatMoney(prices.deposit, language)}
        </li>
      </ul>
    );
  return (
    <form
      aria-label={t("rates.prices")}
      onSubmit={submit.onSubmit(async () => {
        await billing.setRentalPrices({ rent: Number(form.rent), deposit: Number(form.deposit) });
        await onSaved();
      })}
    >
      <p className="muted">{t("rates.pricesHint")}</p>
      <Amount label={t("rates.rent")} min={1} value={form.rent} onChange={(rent) => set({ rent })} />
      <Amount label={t("rates.deposit")} min={1} value={form.deposit} onChange={(deposit) => set({ deposit })} />
      <button disabled={submit.busy}>{t("rates.savePrices")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}

function Teacher({ teacher, director, onSaved }: { teacher: TeacherRates; director: boolean; onSaved: () => Promise<void> }) {
  const { t, language } = useI18n();
  return (
    <section className="card" aria-label={teacher.name}>
      <h3>
        {teacher.name}
        {!teacher.active && <span className="muted"> ({t("teachers.inactive")})</span>}
      </h3>
      {teacher.rates.length === 0 ? (
        <p className="muted">{t("rates.none")}</p>
      ) : (
        <table aria-label={t("rates.of", { name: teacher.name })}>
          <thead>
            <tr>
              <th>{t("rates.validFrom")}</th>
              <th>{t("rates.individual")}</th>
              <th>{t("rates.group")}</th>
            </tr>
          </thead>
          <tbody>
            {teacher.rates.map((rate) => (
              <tr key={rate.valid_from}>
                <td data-label={t("rates.validFrom")}>{formatDate(rate.valid_from, language)}</td>
                <td data-label={t("rates.individual")}>{formatMoney(rate.individual, language)}</td>
                <td data-label={t("rates.group")}>{formatMoney(rate.group, language)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {director && (
        <details>
          <summary>{t("rates.save")}</summary>
          <RateForm teacher={teacher} onSaved={onSaved} />
        </details>
      )}
    </section>
  );
}

function RateForm({ teacher, onSaved }: { teacher: TeacherRates; onSaved: () => Promise<void> }) {
  const { t } = useI18n();
  const latest = teacher.rates.at(-1);
  const [form, setForm] = useState({
    valid_from: today(),
    individual: latest ? String(latest.individual) : "",
    group: latest ? String(latest.group) : "",
  });
  const submit = useSubmit();
  const set = (change: Partial<typeof form>) => {
    submit.touched();
    setForm({ ...form, ...change });
  };
  return (
    <form
      aria-label={t("rates.of", { name: teacher.name })}
      onSubmit={submit.onSubmit(async () => {
        await billing.setRate(teacher.teacher_id, {
          valid_from: form.valid_from,
          individual: Number(form.individual),
          group: Number(form.group),
        });
        await onSaved();
      })}
    >
      <p className="muted">{t("rates.saveHint")}</p>
      <TextField
        label={t("rates.validFrom")}
        type="date"
        value={form.valid_from}
        onChange={(valid_from) => set({ valid_from })}
      />
      <Amount label={t("rates.individual")} min={0} value={form.individual} onChange={(individual) => set({ individual })} />
      <Amount label={t("rates.group")} min={0} value={form.group} onChange={(group) => set({ group })} />
      <button disabled={submit.busy}>{t("rates.save")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}
