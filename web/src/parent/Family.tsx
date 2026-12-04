// The parent's own family: contacts, language and photos at concerts.
import { api } from "../api";
import { useLanguage } from "../i18n";
import type { Family } from "../staff/Families";
import { Form, useData } from "../ui";

export function MyFamily() {
  const { t, setLanguage } = useLanguage();
  const [family, reload] = useData<Family>("school/my/family");
  if (!family) return null;
  return (
    <section>
      <h1>{t("parent.home.title")}</h1>
      <Form
        key={JSON.stringify(family)}
        reset={false}
        submit={t("common.save")}
        done={reload}
        fields={[
          { name: "language", label: t("common.language"), type: "select", options: [["cs", "Čeština"], ["en", "English"]], value: family.language },
          ...family.parents.flatMap((p) => [
            { name: `name:${p.id}`, label: `${t("parent.family.name")} (${p.email})`, value: p.name },
            { name: `phone:${p.id}`, label: `${t("parent.family.phone")} (${p.email})`, value: p.phone, optional: true },
          ]),
          ...family.students.map((s) => ({
            name: `photo:${s.id}`,
            label: `${t("parent.family.photo")}: ${s.first_name} ${s.last_name}`,
            type: "checkbox" as const,
            value: s.photo_consent === true,
          })),
        ]}
        onSubmit={async (v) => {
          await api("PUT", "school/my/family", {
            language: v.language,
            parents: family.parents.map((p) => ({ id: p.id, name: v[`name:${p.id}`], phone: v[`phone:${p.id}`] ?? "" })),
            students: family.students.map((s) => ({ id: s.id, photo_consent: v[`photo:${s.id}`] })),
          });
          setLanguage(v.language as "cs" | "en");
        }}
      />
    </section>
  );
}
