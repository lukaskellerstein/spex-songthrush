import { useState, type FormEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { ApiError } from "../api/client";

export function ErrorText({ error }: { error: unknown }) {
  const { t, i18n } = useTranslation();
  if (!error) return null;
  const code = error instanceof ApiError ? error.code : "unknown";
  const key = i18n.exists(`errors.${code}`) ? `errors.${code}` : "errors.unknown";
  const details = error instanceof ApiError ? error.details : {};
  const extra = Object.values(details).filter((v) => typeof v === "string" || Array.isArray(v));
  return (
    <p className="error" role="alert">
      {t(key)}
      {extra.length > 0 && ` (${extra.flat().join(", ")})`}
    </p>
  );
}

export function Section({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <section>
      {title && <h2>{title}</h2>}
      {children}
    </section>
  );
}

export type Column<R> = [header: string, cell: (row: R) => ReactNode];

export function Table<R>({ rows, columns }: { rows: R[] | undefined; columns: Column<R>[] }) {
  const { t } = useTranslation();
  if (!rows) return <p className="muted">{t("common.loading")}</p>;
  if (rows.length === 0) return <p className="muted">{t("common.nothing")}</p>;
  return (
    <div className="table">
      <table>
        <thead>
          <tr>{columns.map(([header], i) => <th key={i}>{header}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={(row as { id?: string }).id ?? i}>
              {columns.map(([, cell], j) => <td key={j}>{cell(row)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export type Field = {
  name: string;
  label: string;
  type?: "text" | "email" | "password" | "number" | "date" | "time" | "checkbox" | "textarea" | "select";
  options?: [value: string, label: string][];
  required?: boolean;
  value?: string | number | boolean;
};

export type Values = Record<string, string | boolean>;

function initial(fields: Field[]): Values {
  return Object.fromEntries(
    fields.map((f) => [f.name, f.type === "checkbox" ? Boolean(f.value) : String(f.value ?? "")]),
  );
}

export function Form({
  fields,
  submit,
  onSubmit,
  pending,
  error,
}: {
  fields: Field[];
  submit: string;
  onSubmit: (values: Values) => void;
  pending?: boolean;
  error?: unknown;
}) {
  const [values, setValues] = useState<Values>(() => initial(fields));
  const set = (name: string, value: string | boolean) => setValues((v) => ({ ...v, [name]: value }));
  const send = (event: FormEvent) => {
    event.preventDefault();
    onSubmit(values);
  };
  return (
    <form className="fields" onSubmit={send}>
      {fields.map((f) =>
        f.type === "checkbox" ? (
          <label className="check" key={f.name}>
            <input type="checkbox" name={f.name} checked={Boolean(values[f.name])} onChange={(e) => set(f.name, e.target.checked)} />
            {f.label}
          </label>
        ) : (
          <label key={f.name}>
            {f.label}
            {f.type === "select" ? (
              <select name={f.name} required={f.required !== false} value={String(values[f.name] ?? "")} onChange={(e) => set(f.name, e.target.value)}>
                <option value="">—</option>
                {f.options?.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            ) : f.type === "textarea" ? (
              <textarea name={f.name} rows={3} required={f.required !== false} value={String(values[f.name] ?? "")} onChange={(e) => set(f.name, e.target.value)} />
            ) : (
              <input name={f.name} type={f.type ?? "text"} required={f.required !== false} value={String(values[f.name] ?? "")} onChange={(e) => set(f.name, e.target.value)} />
            )}
          </label>
        ),
      )}
      <button disabled={pending}>{submit}</button>
      <ErrorText error={error} />
    </form>
  );
}
