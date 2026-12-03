import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../api/client";
import { useGet, useSend } from "../../api/hooks";
import { ErrorText, Form, Section, Table, type Field, type Values } from "../../components/ui";
import type { Me } from "../../app/App";

type Account = { id: string; name: string; email: string; role: string; disabled: boolean };
type Teacher = { id: string; name: string };

export function Accounts({ me }: { me: Me }) {
  const { t } = useTranslation();
  const accounts = useGet<Account[]>("identity", "/accounts");
  const teachers = useGet<Teacher[]>("school", "/teachers");
  const [round, setRound] = useState(0);
  const create = useSend(
    (v: Values) => api("identity", "/accounts", { body: { ...v, teacher_id: v.teacher_id || null } }),
    () => setRound((n) => n + 1),
  );
  const reset = useSend(({ id, password }: { id: string; password: string }) => api("identity", `/accounts/${id}/password`, { body: { password } }));
  const toggle = useSend((a: Account) => api("identity", `/accounts/${a.id}/${a.disabled ? "enable" : "disable"}`, { method: "POST" }));
  const roles: [string, string][] = [["teacher", t("roles.teacher")]];
  if (me.role === "director") roles.push(["office", t("roles.office")]);
  const fields: Field[] = [
    { name: "name", label: t("common.name") },
    { name: "email", label: t("common.email"), type: "email" },
    { name: "role", label: t("accounts.role"), type: "select", options: roles },
    { name: "teacher_id", label: t("accounts.teacher"), type: "select", required: false, options: teachers.data?.map((x) => [x.id, x.name]) },
    { name: "password", label: t("accounts.initialPassword"), type: "password" },
  ];
  return (
    <Section title={t("nav.accounts")}>
      <Table
        rows={accounts.data}
        columns={[
          [t("common.name"), (a) => a.name],
          [t("common.email"), (a) => a.email],
          [t("accounts.role"), (a) => t(`roles.${a.role}`)],
          ["", (a) => (
            <span className="row">
              <button type="button" className="link" onClick={() => { const password = window.prompt(t("accounts.newPassword")); if (password) reset.mutate({ id: a.id, password }); }}>{t("accounts.resetPassword")}</button>
              <button type="button" className="link" onClick={() => window.confirm(t("common.confirm")) && toggle.mutate(a)}>{a.disabled ? t("accounts.enable") : t("accounts.disable")}</button>
            </span>
          )],
        ]}
      />
      <ErrorText error={reset.error ?? toggle.error} />
      <h2>{t("common.add")}</h2>
      <Form key={round} fields={fields} submit={t("common.save")} onSubmit={(v) => create.mutate(v)} error={create.error} pending={create.isPending} />
    </Section>
  );
}
