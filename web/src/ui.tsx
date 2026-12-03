import { createContext, FormEvent, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, ApiError } from "./api";
import { errorText, Lang, t } from "./i18n";

export type Me = { id: string; name: string; role: "parent" | "teacher" | "office" | "director"; language: Lang };

type Ctx = { lang: Lang; setLang: (l: Lang) => void; me: Me | null; setMe: (m: Me | null) => void; say: (text: string, bad?: boolean) => void };
export const App = createContext<Ctx>(null as unknown as Ctx);
export const useApp = () => useContext(App);
export const useT = () => {
  const { lang } = useApp();
  return (key: string) => t(lang, key);
};

/** Run a change, show what went wrong, report whether it worked. */
export function useAction() {
  const { lang, say } = useApp();
  return useCallback(
    async (fn: () => Promise<unknown>, done?: string) => {
      try {
        await fn();
        say(done ?? t(lang, "saved"));
        return true;
      } catch (e) {
        const err = e instanceof ApiError ? e : new ApiError("unknown");
        say(errorText(lang, err.code, err.params), true);
        return false;
      }
    },
    [lang, say],
  );
}

export function useLoad<T = any>(path: string | null) {
  const { lang, say } = useApp();
  const [data, setData] = useState<T | null>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let current = true;
    setData(null);
    if (path === null) return;
    api<T>(path).then(
      (d) => current && setData(d),
      (e: ApiError) => current && say(errorText(lang, e.code, e.params), true),
    );
    return () => void (current = false);
  }, [path, version]);
  return { data, reload: () => setVersion((v) => v + 1) };
}

export type Field = {
  name: string;
  label: string;
  type?: "text" | "email" | "password" | "date" | "time" | "number" | "checkbox" | "textarea" | "select";
  options?: [value: string | number, label: string][];
  initial?: unknown;
  optional?: boolean;
};

type Values = Record<string, any>;

function initialValues(fields: Field[]): Values {
  return Object.fromEntries(fields.map((f) => [f.name, f.initial ?? (f.type === "checkbox" ? false : "")]));
}

/** A form from a list of fields. Empty values are sent as null, numbers as numbers. */
export function Form(props: { fields: Field[]; submit: string; onSubmit: (v: Values) => Promise<boolean | void>; reset?: boolean; onChange?: (v: Values) => void; inline?: boolean }) {
  const [values, setValues] = useState<Values>(() => initialValues(props.fields));
  const [busy, setBusy] = useState(false);
  const set = (name: string, value: unknown) => {
    const next = { ...values, [name]: value };
    setValues(next);
    props.onChange?.(next);
  };
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    const out = Object.fromEntries(
      props.fields.map((f) => {
        let v = values[f.name];
        if (v === "" && f.type !== "textarea" && f.type !== "text" && f.type !== undefined) v = null;
        else if (f.type === "number" || (f.type === "select" && typeof f.options?.[0]?.[0] === "number" && v !== "")) v = Number(v);
        return [f.name, v];
      }),
    );
    const ok = await props.onSubmit(out);
    setBusy(false);
    if (ok !== false && props.reset) setValues(initialValues(props.fields));
  }
  return (
    <form onSubmit={submit} className={props.inline ? "inline" : ""}>
      {props.fields.map((f) => {
        const common = { id: f.name, required: !f.optional && f.type !== "checkbox", value: values[f.name] ?? "", onChange: (e: any) => set(f.name, e.target.value) };
        return (
          <label key={f.name} className={f.type === "checkbox" ? "check" : ""}>
            {f.type === "checkbox" && <input type="checkbox" checked={!!values[f.name]} onChange={(e) => set(f.name, e.target.checked)} />}
            <span>{f.label}</span>
            {f.type === "select" ? (
              <select {...common}>
                <option value="">—</option>
                {f.options?.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            ) : f.type === "textarea" ? (
              <textarea {...common} rows={4} />
            ) : f.type !== "checkbox" ? (
              <input {...common} type={f.type ?? "text"} />
            ) : null}
          </label>
        );
      })}
      <button disabled={busy}>{props.submit}</button>
    </form>
  );
}

export function Table({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  const tr = useT();
  if (!rows.length) return <p className="muted">{tr("nothing")}</p>;
  return (
    <div className="scroll">
      <table>
        <thead><tr>{head.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

export const Card = ({ title, children }: { title?: ReactNode; children: ReactNode }) => (
  <section className="card">{title && <h2>{title}</h2>}{children}</section>
);

export const Loading = () => <p className="muted">{useT()("loading")}</p>;

/** A button that shows a form below it when pressed. */
export function Toggle({ label, children }: { label: string; children: (close: () => void) => ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="secondary" onClick={() => setOpen(!open)}>{label}</button>
      {open && <div className="panel">{children(() => setOpen(false))}</div>}
    </>
  );
}
