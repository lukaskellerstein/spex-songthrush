import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { api, type Service } from "../api/client";
import { useGet, useSend } from "../api/hooks";
import { ErrorText, Form, Section, Table, type Column, type Field, type Values } from "./ui";

type Row = { id: string } & Record<string, unknown>;

/** Turns form strings into what the service expects. */
export function body(fields: Field[], values: Values): Record<string, unknown> {
  return Object.fromEntries(
    fields.map((f) => {
      const value = values[f.name];
      if (f.type === "checkbox") return [f.name, Boolean(value)];
      if (value === "") return [f.name, f.required === false ? (f.type === "text" || f.type === "textarea" || !f.type ? "" : null) : value];
      if (f.type === "number") return [f.name, Number(value)];
      return [f.name, value];
    }),
  );
}

function shown(field: Field, row: Row, yes: string): ReactNode {
  const value = row[field.name];
  if (field.type === "checkbox") return value ? yes : "";
  if (field.type === "select") return field.options?.find(([v]) => v === String(value))?.[1] ?? "";
  if (field.type === "time" && typeof value === "string") return value.slice(0, 5);
  return String(value ?? "");
}

export function Crud({
  title,
  service,
  path,
  fields,
  actions,
  warn,
}: {
  title: string;
  service: Service;
  path: string;
  fields: Field[];
  actions?: (row: Row) => ReactNode;
  /** Text to confirm before saving, when saving would change something else too. */
  warn?: (body: Record<string, unknown>) => Promise<string | null>;
}) {
  const { t } = useTranslation();
  const list = useGet<Row[]>(service, path);
  const [editing, setEditing] = useState<Row | null>(null);
  const [round, setRound] = useState(0);
  const done = () => {
    setEditing(null);
    setRound((n) => n + 1);
  };
  const save = useSend(async (values: Values) => {
    const sent = body(fields, values);
    const warning = await warn?.(sent);
    if (warning && !window.confirm(warning)) return;
    await api(service, editing ? `${path}/${editing.id}` : path, { method: editing ? "PUT" : "POST", body: sent });
  }, done);
  const remove = useSend((row: Row) => api(service, `${path}/${row.id}`, { method: "DELETE" }), done);
  const columns: Column<Row>[] = fields.map((f) => [f.label, (row) => shown(f, row, t("common.yes"))]);
  columns.push([
    "",
    (row) => (
      <span className="row">
        <button type="button" className="link" onClick={() => setEditing(row)}>{t("common.edit")}</button>
        <button type="button" className="link" onClick={() => window.confirm(t("common.confirmDelete")) && remove.mutate(row)}>{t("common.delete")}</button>
        {actions?.(row)}
      </span>
    ),
  ]);
  const prefilled = fields.map((f) => ({
    ...f,
    value: editing ? (f.type === "checkbox" ? Boolean(editing[f.name]) : f.type === "time" ? String(editing[f.name] ?? "").slice(0, 5) : String(editing[f.name] ?? "")) : f.value,
  }));
  return (
    <Section title={title}>
      <Table rows={list.data} columns={columns} />
      <ErrorText error={list.error ?? remove.error} />
      <h2>{editing ? t("common.edit") : t("common.add")}</h2>
      <Form key={`${editing?.id ?? "new"}-${round}`} fields={prefilled} submit={t("common.save")} onSubmit={(v) => save.mutate(v)} pending={save.isPending} error={save.error} />
      {editing && <button type="button" className="secondary" onClick={done}>{t("common.cancel")}</button>}
    </Section>
  );
}
