import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../api/client";
import { useGet, useSend } from "../../api/hooks";
import { ErrorText, Form, Section, type Values } from "../../components/ui";

type Course = { id: string; name_cs: string; name_en: string; minutes: number };

export function Apply() {
  const { t, i18n } = useTranslation();
  const courses = useGet<Course[]>("school", "/public/courses");
  const [sent, setSent] = useState(false);
  const send = useSend((v: Values) => api("school", "/public/applications", { body: { ...v, language: i18n.language } }), () => setSent(true));
  if (sent) return <Section title={t("nav.apply")}><p className="ok">{t("apply.checkEmail")}</p></Section>;
  const name = (c: Course) => `${i18n.language === "en" ? c.name_en : c.name_cs} (${c.minutes} min)`;
  return (
    <Section title={t("nav.apply")}>
      <p>{t("apply.intro")}</p>
      <Form
        fields={[
          { name: "child_name", label: t("apply.childName") },
          { name: "birth_date", label: t("families.birthDate"), type: "date" },
          { name: "course_id", label: t("apply.course"), type: "select", options: courses.data?.map((c) => [c.id, name(c)]) },
          { name: "preferred_times", label: t("apply.times") },
          { name: "experience", label: t("families.plays"), type: "textarea", required: false },
          { name: "contact_name", label: t("families.contactName") },
          { name: "email", label: t("common.email"), type: "email" },
          { name: "phone", label: t("common.phone"), required: false },
        ]}
        submit={t("apply.send")}
        onSubmit={(v) => send.mutate(v)}
        pending={send.isPending}
        error={send.error}
      />
      <ErrorText error={courses.error} />
    </Section>
  );
}
