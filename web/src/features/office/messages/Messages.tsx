import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Form, Section, Table, type Values } from "../../../components/ui";

type Named = { id: string; name?: string; name_cs?: string };
type Message = { id: string; topic: string; channel: string; recipient: string; error: string; created_at: string };

export function Messages() {
  const { t } = useTranslation();
  const [audience, setAudience] = useState("school");
  const [draft, setDraft] = useState<Record<string, unknown> | null>(null);
  const [sent, setSent] = useState<number | null>(null);
  const teachers = useGet<Named[]>("school", "/teachers");
  const courses = useGet<Named[]>("school", "/courses");
  const failed = useGet<Message[]>("messages", "/messages?state=failed");
  const preview = useSend((body: Record<string, unknown>) =>
    api<{ families: number; skipped: number }>("messages", "/announcements/preview", { body }),
  );
  const send = useSend(
    (body: Record<string, unknown>) => api<{ families: number }>("messages", "/announcements", { body }),
    (result) => {
      setSent(result.families);
      setDraft(null);
      preview.reset();
    },
  );
  const retry = useSend((id: string) => api("messages", `/messages/${id}/retry`, { method: "POST" }));
  const check = (v: Values) => {
    const body = { ...v, audience, audience_id: audience === "school" ? null : v.audience_id };
    setSent(null);
    setDraft(body);
    preview.mutate(body);
  };
  const choices = (audience === "teacher" ? teachers.data : courses.data) ?? [];
  return (
    <>
      <Section title={t("messages.announcement")}>
        <label>
          {t("messages.audience")}
          <select name="audience" value={audience} onChange={(e) => { setAudience(e.target.value); setDraft(null); preview.reset(); }}>
            {["school", "teacher", "course"].map((a) => <option key={a} value={a}>{t(`messages.to_${a}`)}</option>)}
          </select>
        </label>
        <Form
          key={audience}
          fields={[
            ...(audience === "school" ? [] : [{ name: "audience_id", label: t(`messages.to_${audience}`), type: "select" as const, options: choices.map((c): [string, string] => [c.id, c.name ?? c.name_cs ?? ""]) }]),
            { name: "subject_cs", label: t("messages.subject_cs") },
            { name: "body_cs", label: t("messages.body_cs"), type: "textarea" },
            { name: "subject_en", label: t("messages.subject_en") },
            { name: "body_en", label: t("messages.body_en"), type: "textarea" },
          ]}
          submit={t("messages.preview")}
          onSubmit={check}
          error={preview.error}
          pending={preview.isPending}
        />
        {draft && preview.data && (
          <p>
            {t("messages.reach", preview.data)}{" "}
            <button type="button" disabled={send.isPending} onClick={() => send.mutate(draft)}>{t("messages.send")}</button>
          </p>
        )}
        {sent !== null && <p role="status">{t("messages.sent", { families: sent })}</p>}
        <ErrorText error={send.error} />
      </Section>
      <Section title={t("messages.failed")}>
        <Table rows={failed.data} columns={[
          [t("messages.recipient"), (m) => m.recipient],
          [t("messages.kind"), (m) => `${t(`topics.${m.topic}`)} (${m.channel})`],
          [t("messages.error"), (m) => m.error],
          ["", (m) => m.topic !== "sign_in" && <button type="button" className="link" onClick={() => retry.mutate(m.id)}>{t("messages.retry")}</button>],
        ]} />
        <ErrorText error={retry.error ?? failed.error} />
      </Section>
    </>
  );
}
