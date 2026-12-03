import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Form, Section, Table, type Values } from "../../../components/ui";

type Family = { id: string; left_on: string | null; contacts: { name: string; email: string }[] };
type Held = Family & { owed: string; credit: number };

const names = (family: Family) => family.contacts.map((c) => `${c.name} (${c.email})`).join(", ");

export function Leaving() {
  const { t } = useTranslation();
  const families = useGet<Family[]>("school", "/families");
  const held = useGet<Held[]>("school", "/erasure/held");
  const [round, setRound] = useState(0);
  const leave = useSend(
    (v: Values) => api("school", `/families/${v.family_id}/leave`, { body: { left_on: v.left_on } }),
    () => setRound((n) => n + 1),
  );
  const send = (v: Values) => {
    if (window.confirm(t("privacy.reallyLeave"))) leave.mutate(v);
  };
  return (
    <>
      <Section title={t("privacy.leaving")}>
        <Form key={round} fields={[
          { name: "family_id", label: t("billing.family"), type: "select", options: families.data?.filter((f) => !f.left_on).map((f) => [f.id, names(f)]) },
          { name: "left_on", label: t("privacy.leftOn"), type: "date" },
        ]} submit={t("privacy.record")} onSubmit={send} error={leave.error} pending={leave.isPending} />
        <Table rows={families.data?.filter((f) => f.left_on)} columns={[
          [t("billing.family"), names],
          [t("privacy.leftOn"), (f) => f.left_on],
        ]} />
      </Section>
      <Section title={t("privacy.held")}>
        <p className="muted">{t("privacy.heldExplain")}</p>
        <Table rows={held.data} columns={[
          [t("billing.family"), names],
          [t("privacy.leftOn"), (f) => f.left_on],
          [t("billing.owed"), (f) => `${f.owed} Kč`],
          [t("billing.credit"), (f) => `${f.credit} Kč`],
        ]} />
        <ErrorText error={held.error} />
      </Section>
    </>
  );
}
