/** The office's instruments: the stock, renting, returns and repaid deposits. */
import { useState } from "react";

import {
  billing,
  KINDS,
  SIZES,
  type Instrument,
  type InstrumentData,
  type Kind,
  type Rentable,
  type Rental,
  type Size,
} from "../../api/billing";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, today } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { Check, TextField } from "../joining/fields";
import { DepositLine } from "./DepositLine";

export function InstrumentsPage() {
  const { t } = useI18n();
  const stock = useLoad(billing.instruments);
  const rentals = useLoad(billing.rentals);
  const rentable = useLoad(billing.rentable);
  const reload = async () => {
    await Promise.all([stock.reload(), rentals.reload(), rentable.reload()]);
  };
  const open = rentals.data?.filter((rental) => rental.returned_on === null) ?? [];
  const returned = rentals.data?.filter((rental) => rental.returned_on !== null) ?? [];
  const card = (rental: Rental) => <RentalCard key={rental.id} rental={rental} onChanged={reload} />;
  const error = stock.error ?? rentals.error ?? rentable.error;
  return (
    <>
      <h1>{t("instruments.title")}</h1>
      <ErrorMessage error={error} />
      {(stock.data === null || rentals.data === null) && !error && <p>{t("app.loading")}</p>}
      {rentals.data && (
        <>
          <h2>{t("instruments.rentals")}</h2>
          {open.length === 0 && <p className="muted">{t("instruments.noRentals")}</p>}
          {open.map(card)}
          {returned.length > 0 && (
            <>
              <h2>{t("instruments.returned")}</h2>
              {returned.map(card)}
            </>
          )}
        </>
      )}
      {stock.data && (
        <>
          <h2>{t("instruments.stock")}</h2>
          {stock.data.length === 0 && <p className="muted">{t("instruments.empty")}</p>}
          {stock.data.map((instrument) => (
            <InstrumentCard
              key={instrument.id}
              instrument={instrument}
              rentable={rentable.data ?? []}
              onChanged={reload}
            />
          ))}
          <NewInstrument onSaved={reload} />
        </>
      )}
    </>
  );
}

/** Run an action, then load again, also after a refusal: someone else may have done it. */
function useAction(onChanged: () => Promise<void>) {
  const submit = useSubmit();
  const act = (action: () => Promise<unknown>) =>
    submit.run(async () => {
      try {
        await action();
      } finally {
        await onChanged();
      }
    });
  return { ...submit, act };
}

function RentalCard({ rental, onChanged }: { rental: Rental; onChanged: () => Promise<void> }) {
  const { t, language } = useI18n();
  const title = `${rental.instrument_cs}: ${rental.student_name}`;
  const submit = useAction(onChanged);
  const [form, setForm] = useState({ good: "", condition: "", repair: false, returned_on: today() });
  const [note, setNote] = useState("");
  const set = (change: Partial<typeof form>) => setForm({ ...form, ...change });
  return (
    <section className="card" aria-label={title}>
      <h3>{title}</h3>
      <p>
        {rental.family_name && `${rental.family_name} · `}
        {t("instruments.since", { date: formatDate(rental.rented_on, language), term: rental.term_name_cs })}
      </p>
      {rental.returned_on && (
        <p>
          {t("instruments.returnedLine", { date: formatDate(rental.returned_on, language) })} ·{" "}
          {t(rental.returned_good ? "instruments.good" : "instruments.damaged")}
          {rental.return_note && ` · ${rental.return_note}`}
        </p>
      )}
      <DepositLine rental={rental} />
      {rental.deposit_repaid_note && <p className="muted">{rental.deposit_repaid_note}</p>}
      {rental.returned_on === null && (
        <details>
          <summary>{t("instruments.takeBack")}</summary>
          <form
            aria-label={t("instruments.returnOf", { name: title })}
            onSubmit={(event) => {
              event.preventDefault();
              if (!window.confirm(t("instruments.takeBackConfirm", { name: title }))) return;
              submit.act(() => billing.takeBack(rental.id, { ...form, good: form.good === "good" }));
            }}
          >
            <label>
              {t("instruments.result")}
              <select required value={form.good} onChange={(e) => set({ good: e.target.value })}>
                <option value="">{t("common.choose")}</option>
                <option value="good">{t("instruments.good")}</option>
                <option value="damaged">{t("instruments.damaged")}</option>
              </select>
            </label>
            <TextField
              label={t("instruments.condition")}
              maxLength={500}
              value={form.condition}
              onChange={(condition) => set({ condition })}
            />
            <Check label={t("instruments.repair")} checked={form.repair} onChange={(repair) => set({ repair })} />
            <TextField
              label={t("instruments.returnedOn")}
              type="date"
              value={form.returned_on}
              onChange={(returned_on) => set({ returned_on })}
            />
            <button disabled={submit.busy}>{t("instruments.takeBack")}</button>
          </form>
        </details>
      )}
      {rental.deposit === "to_repay" && (
        <form
          aria-label={t("instruments.depositRepay")}
          onSubmit={(event) => {
            event.preventDefault();
            if (!window.confirm(t("instruments.depositConfirm", { name: title }))) return;
            submit.act(() => billing.depositRepaid(rental.id, note));
          }}
        >
          <TextField
            label={t("instruments.depositNote")}
            required={false}
            maxLength={500}
            value={note}
            onChange={setNote}
          />
          <button disabled={submit.busy}>{t("instruments.depositRepay")}</button>
        </form>
      )}
      {rental.deletable && (
        <div className="actions">
          <button
            type="button"
            className="secondary"
            disabled={submit.busy}
            onClick={() => {
              if (window.confirm(t("instruments.deleteConfirm", { name: title })))
                submit.act(() => billing.deleteRental(rental.id));
            }}
          >
            {t("instruments.delete")}
          </button>
        </div>
      )}
      <ErrorMessage error={submit.error} />
    </section>
  );
}

function InstrumentCard({
  instrument,
  rentable,
  onChanged,
}: {
  instrument: Instrument;
  rentable: Rentable[];
  onChanged: () => Promise<void>;
}) {
  const { t } = useI18n();
  const name = [t(`instrument.${instrument.kind}`), instrument.size, instrument.number].filter(Boolean).join(" ");
  // Held here: the edit form starts again after a save, and the confirmation must outlive it.
  const saving = useSubmit();
  return (
    <section className="card" aria-label={name}>
      <h3>{name}</h3>
      <p>
        <strong>{t(`instruments.state.${instrument.state}`)}</strong> · {instrument.condition}
      </p>
      {instrument.state === "available" && (
        <details>
          <summary>{t("instruments.rent")}</summary>
          <RentForm instrument={instrument} name={name} rentable={rentable} onChanged={onChanged} />
        </details>
      )}
      <details>
        <summary>{t("common.edit")}</summary>
        {/* Starts again when the instrument has changed. */}
        <EditForm key={JSON.stringify(instrument)} instrument={instrument} submit={saving} onSaved={onChanged} />
      </details>
    </section>
  );
}

function RentForm({
  instrument,
  name,
  rentable,
  onChanged,
}: {
  instrument: Instrument;
  name: string;
  rentable: Rentable[];
  onChanged: () => Promise<void>;
}) {
  const { t } = useI18n();
  const submit = useAction(onChanged);
  const [termId, setTermId] = useState("");
  const [studentId, setStudentId] = useState("");
  const students = rentable.find((term) => term.term_id === termId)?.students ?? [];
  return (
    <form
      aria-label={t("instruments.rentOf", { number: instrument.number })}
      onSubmit={(event) => {
        event.preventDefault();
        const student = students.find((one) => one.student_id === studentId);
        if (!student) return; // gone from the list since it was chosen
        const question = t("instruments.rentConfirm", { instrument: name, name: student.student_name });
        if (!window.confirm(question)) return;
        submit.act(() => billing.rent(instrument.id, studentId, termId));
      }}
    >
      <label>
        {t("instruments.term")}
        <select
          required
          value={termId}
          onChange={(e) => {
            setTermId(e.target.value);
            setStudentId("");
          }}
        >
          <option value="">{t("common.choose")}</option>
          {rentable.map((term) => (
            <option key={term.term_id} value={term.term_id}>
              {term.name_cs}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("instruments.student")}
        <select required value={studentId} onChange={(e) => setStudentId(e.target.value)}>
          <option value="">{t("common.choose")}</option>
          {students.map((student) => (
            <option key={student.student_id} value={student.student_id}>
              {student.student_name}
              {student.family_name && ` (${student.family_name})`}
            </option>
          ))}
        </select>
      </label>
      <button disabled={submit.busy}>{t("instruments.rent")}</button>
      <ErrorMessage error={submit.error} />
    </form>
  );
}

type Form = { number: string; kind: Kind; size: Size | ""; condition: string };

const data = (form: Form): InstrumentData => ({
  ...form,
  size: form.kind === "violin" ? (form.size as Size) : null,
});

function Fields({ form, onChange }: { form: Form; onChange: (form: Form) => void }) {
  const { t } = useI18n();
  const set = (change: Partial<Form>) => onChange({ ...form, ...change });
  return (
    <>
      <TextField
        label={t("instruments.number")}
        maxLength={50}
        value={form.number}
        onChange={(number) => set({ number })}
      />
      <label>
        {t("instruments.kind")}
        <select value={form.kind} onChange={(e) => set({ kind: e.target.value as Kind })}>
          {KINDS.map((kind) => (
            <option key={kind} value={kind}>
              {t(`instrument.${kind}`)}
            </option>
          ))}
        </select>
      </label>
      {form.kind === "violin" && (
        <label>
          {t("instruments.size")}
          <select required value={form.size} onChange={(e) => set({ size: e.target.value as Size })}>
            <option value="">{t("common.choose")}</option>
            {SIZES.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
        </label>
      )}
      <TextField
        label={t("instruments.condition")}
        maxLength={500}
        value={form.condition}
        onChange={(condition) => set({ condition })}
      />
    </>
  );
}

function EditForm({
  instrument,
  submit,
  onSaved,
}: {
  instrument: Instrument;
  submit: ReturnType<typeof useSubmit>;
  onSaved: () => Promise<void>;
}) {
  const { t } = useI18n();
  const [form, setForm] = useState<Form>({
    number: instrument.number,
    kind: instrument.kind,
    size: instrument.size ?? "",
    condition: instrument.condition,
  });
  const [state, setState] = useState(instrument.state);
  return (
    <form
      aria-label={t("instruments.edit", { number: instrument.number })}
      onSubmit={submit.onSubmit(async () => {
        await billing.editInstrument(instrument.id, { ...data(form), state: state === "rented" ? null : state });
        await onSaved();
      })}
    >
      <Fields
        form={form}
        onChange={(next) => {
          submit.touched();
          setForm(next);
        }}
      />
      {instrument.state !== "rented" && (
        <label>
          {t("instruments.availability")}
          <select
            value={state}
            onChange={(e) => {
              submit.touched();
              setState(e.target.value as "available" | "repair");
            }}
          >
            <option value="available">{t("instruments.state.available")}</option>
            <option value="repair">{t("instruments.state.repair")}</option>
          </select>
        </label>
      )}
      <button disabled={submit.busy}>{t("common.save")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}

const empty: Form = { number: "", kind: "violin", size: "", condition: "" };

function NewInstrument({ onSaved }: { onSaved: () => Promise<void> }) {
  const { t } = useI18n();
  const [form, setForm] = useState<Form>(empty);
  const submit = useSubmit();
  return (
    <form
      aria-label={t("instruments.new")}
      onSubmit={submit.onSubmit(async () => {
        await billing.addInstrument(data(form));
        setForm({ ...empty, kind: form.kind });
        await onSaved();
      })}
    >
      <h2>{t("instruments.new")}</h2>
      <Fields
        form={form}
        onChange={(next) => {
          submit.touched();
          setForm(next);
        }}
      />
      <button disabled={submit.busy}>{t("instruments.add")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}
