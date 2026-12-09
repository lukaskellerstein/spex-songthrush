import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../api/client";
import { useSend } from "../../api/hooks";
import { Form, Section, ErrorText, type Values } from "../../components/ui";

export function SignIn() {
  const { t, i18n } = useTranslation();
  const [sent, setSent] = useState(false);
  const link = useSend(
    (v: Values) => api("identity", "/sign-in/link", { body: { email: v.email, language: i18n.language } }),
    () => setSent(true),
  );
  const password = useSend((v: Values) => api("identity", "/sign-in/password", { body: v }), () => window.location.assign("/"));
  return (
    <>
      <Section title={t("signIn.parents")}>
        <p>{t("signIn.parentsHelp")}</p>
        {sent ? (
          <p className="ok">{t("signIn.sent")}</p>
        ) : (
          <Form fields={[{ name: "email", label: t("common.email"), type: "email" }]} submit={t("signIn.sendLink")} onSubmit={(v) => link.mutate(v)} error={link.error} pending={link.isPending} />
        )}
      </Section>
      <Section title={t("signIn.staff")}>
        <Form
          fields={[
            { name: "email", label: t("common.email"), type: "email" },
            { name: "password", label: t("common.password"), type: "password" },
          ]}
          submit={t("signIn.signIn")}
          onSubmit={(v) => password.mutate(v)}
          error={password.error}
          pending={password.isPending}
        />
      </Section>
    </>
  );
}

/** Opening the link only shows a button, so that mail scanners cannot use it up. */
export function LinkLanding() {
  const { t } = useTranslation();
  const [confirmed, setConfirmed] = useState(false);
  const use = useSend(
    () => api<{ application_confirmed?: boolean; summer_course_id?: string }>("identity", "/sign-in/link/use", { body: { token: new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "" } }),
    (result) => (result.application_confirmed ? setConfirmed(true) : window.location.assign(result.summer_course_id ? "/summer" : "/")),
  );
  return (
    <Section title={t("signIn.signIn")}>
      {confirmed ? <p className="ok">{t("apply.confirmed")}</p> : <button onClick={() => use.mutate()} disabled={use.isPending}>{t("signIn.continue")}</button>}
      <ErrorText error={use.error} />
    </Section>
  );
}
