// The few building blocks that every screen uses: load, list, form, button.
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { api, ApiError } from "./api";
import { useLanguage, type Key } from "./i18n";
import cs from "./locales/cs.json";

export function useData<T>(path: string | null): [T | undefined, () => void] {
  const [data, setData] = useState<T>();
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let current = true;
    if (path) api<T>("GET", path).then((d) => current && setData(d), () => current && setData(undefined));
    return () => {
      current = false;
    };
  }, [path, version]);
  return [data, useCallback(() => setVersion((v) => v + 1), [])];
}

export function useErrorText() {
  const { t } = useLanguage();
  return (error: unknown) => {
    const key = `error.${error instanceof ApiError ? error.code : ""}`;
    const staff = `staff.${key}`;
    if (`parent.${key}` in cs) return t(`parent.${key}` as Key);
    return staff in cs ? t(staff as Key) : t("common.error");
  };
}

export interface Field {
  name: string;
  label: string;
  type?: "text" | "email" | "number" | "date" | "time" | "password" | "checkbox" | "textarea" | "select";
  options?: [string, string][];
  value?: string | number | boolean | null;
  optional?: boolean;
}

export type Values = Record<string, string | number | boolean | null>;

function read(form: HTMLFormElement, fields: Field[]): Values {
  const data = new FormData(form);
  return Object.fromEntries(
    fields.map((f) => {
      if (f.type === "checkbox") return [f.name, data.has(f.name)];
      const raw = String(data.get(f.name) ?? "");
      if (raw === "") return [f.name, f.optional ? null : ""];
      return [f.name, f.type === "number" ? Number(raw) : raw];
    }),
  );
}

export function Form({
  fields,
  submit,
  onSubmit,
  done,
  reset = true,
}: {
  fields: Field[];
  submit: string;
  onSubmit: (values: Values) => Promise<unknown>;
  done?: () => void;
  reset?: boolean;
}) {
  const { t } = useLanguage();
  const errorText = useErrorText();
  const [message, setMessage] = useState<{ error: boolean; text: string }>();

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    try {
      await onSubmit(read(form, fields));
      if (reset) form.reset();
      setMessage({ error: false, text: t("common.saved") });
      done?.();
    } catch (error) {
      setMessage({ error: true, text: errorText(error) });
    }
  }

  return (
    <form onSubmit={send}>
      {fields.map((f) => (
        <label key={f.name} className={f.type === "checkbox" ? "check" : undefined}>
          {f.label}
          {f.type === "select" ? (
            <select name={f.name} required={!f.optional} defaultValue={String(f.value ?? "")}>
              <option value="">{t("common.choose")}</option>
              {f.options?.map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
          ) : f.type === "textarea" ? (
            <textarea name={f.name} required={!f.optional} defaultValue={String(f.value ?? "")} rows={4} />
          ) : f.type === "checkbox" ? (
            <input name={f.name} type="checkbox" defaultChecked={Boolean(f.value)} />
          ) : (
            <input
              name={f.name}
              type={f.type ?? "text"}
              required={!f.optional}
              defaultValue={f.value === undefined || f.value === null ? "" : String(f.value)}
            />
          )}
        </label>
      ))}
      <button>{submit}</button>
      {message && <p role={message.error ? "alert" : "status"}>{message.text}</p>}
    </form>
  );
}

export function Table({ head, rows }: { head: string[]; rows: ReactNode[][] | undefined }) {
  const { t } = useLanguage();
  if (!rows) return null;
  if (!rows.length) return <p>{t("common.empty")}</p>;
  return (
    <table>
      <thead>
        <tr>
          {head.map((h, i) => (
            <th key={i}>{h}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i}>
            {row.map((cell, j) => (
              <td key={j}>{cell}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// A button that calls the API, shows why it failed, and reloads when it worked.
export function Act({ label, run, done }: { label: string; run: () => Promise<unknown>; done?: () => void }) {
  const errorText = useErrorText();
  const [error, setError] = useState("");
  const click = () =>
    run().then(
      () => {
        setError("");
        done?.();
      },
      (e) => setError(errorText(e)),
    );
  return (
    <>
      <button type="button" onClick={click}>
        {label}
      </button>
      {error && <span role="alert">{error}</span>}
    </>
  );
}
