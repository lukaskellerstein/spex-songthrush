// Applying for a place, the privacy notice, and answering an offer.
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useLanguage, type Key } from "../i18n";
import { Act, Form, useData } from "../ui";
import { useDates } from "./Lessons";

// A placeholder. The school replaces the text before real use.
export function Privacy() {
  const { t } = useLanguage();
  return (
    <section>
      <h1>{t("parent.privacy.title")}</h1>
      <p><strong>{t("parent.privacy.placeholder")}</strong></p>
      {(["what", "why", "who", "long", "rights"] as const).map((part) => (
        <p key={part}>{t(`parent.privacy.${part}` as Key)}</p>
      ))}
      <Link to="/parent">{t("parent.nav.home")}</Link>
    </section>
  );
}

interface PublicCourse {
  id: string;
  kind: string;
  name_cs: string;
  name_en: string;
}

export function Apply() {
  const { t, language } = useLanguage();
  const [courses] = useData<PublicCourse[]>("school/public/courses");
  const [sent, setSent] = useState(false);
  if (sent) return <p role="status">{t("parent.apply.sent")}</p>;
  const text = (name: string, key: Key, type?: "email" | "date" | "textarea", optional?: boolean) =>
    ({ name, label: t(key), type, optional });
  return (
    <section>
      <h1>{t("parent.apply.title")}</h1>
      <p><Link to="/parent/privacy">{t("parent.privacy.title")}</Link></p>
      <Form
        submit={t("parent.apply.send")}
        fields={[
          text("parent_name", "parent.apply.parentName"),
          text("email", "parent.signin.email", "email"),
          text("phone", "parent.family.phone"),
          text("first_name", "parent.apply.firstName"),
          text("last_name", "parent.apply.lastName"),
          text("birth_date", "parent.apply.birthDate", "date"),
          { name: "course_id", label: t("parent.lessons.course"), type: "select",
            options: (courses ?? []).map((c) => [c.id, language === "en" ? c.name_en : c.name_cs]) },
          { name: "minutes", label: t("parent.apply.minutes"), type: "select", optional: true,
            options: [["30", "30 min"], ["45", "45 min"], ["60", "60 min"]] },
          text("preferred", "parent.apply.preferred", "textarea", true),
          text("plays", "parent.apply.plays", "textarea", true),
          { name: "privacy", label: t("parent.apply.privacy"), type: "checkbox" },
        ]}
        onSubmit={async (v) => {
          await api("POST", "school/public/apply", { ...v, language, minutes: v.minutes ? Number(v.minutes) : null,
            preferred: v.preferred ?? "", plays: v.plays ?? "" });
          setSent(true);
        }}
      />
    </section>
  );
}

interface Application {
  id: string;
  student: string;
  course_cs: string;
  course_en: string;
  status: string;
  offer: { teacher: string; weekday: number; start: string; start_date: string } | null;
  trial: { date: string; start: string; teacher: string; room: string } | null;
}

export function MyApplications() {
  const { t, language } = useLanguage();
  const date = useDates();
  const [items, reload] = useData<Application[]>("school/my/applications");
  const answer = (id: string, accept: boolean) => api("POST", `school/my/applications/${id}/answer`, { accept });
  return (
    <section>
      <h1>{t("parent.applications.title")}</h1>
      <p><Link to="/parent/apply">{t("parent.apply.title")}</Link></p>
      {items?.length === 0 && <p>{t("common.empty")}</p>}
      {items?.map((a) => (
        <article key={a.id}>
          <h2>{a.student}: {language === "en" ? a.course_en : a.course_cs}</h2>
          <p>{t(`parent.applications.${a.status}` as Key)}</p>
          {a.trial && <p>{t("parent.applications.trial")}: {date(a.trial.date)} {a.trial.start}, {a.trial.teacher}, {a.trial.room}</p>}
          {a.status === "offered" && a.offer && (
            <>
              <p>
                {t(`parent.day.${a.offer.weekday}` as Key)} {a.offer.start}, {a.offer.teacher}; {t("parent.applications.from")} {date(a.offer.start_date)}
              </p>
              <Act label={t("parent.applications.accept")} done={reload} run={() => answer(a.id, true)} />
              <Act label={t("parent.applications.decline")} done={reload} run={() => answer(a.id, false)} />
            </>
          )}
        </article>
      ))}
    </section>
  );
}
