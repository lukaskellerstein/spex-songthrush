// Which messages the parent wants.
import { api } from "../api";
import { useLanguage, type Key } from "../i18n";
import { Form, useData } from "../ui";

export function MyChoices() {
  const { t } = useLanguage();
  const [choices, reload] = useData<Record<string, boolean>>("messages/my/choices");
  if (!choices) return null;
  return (
    <section>
      <h1>{t("parent.choices.title")}</h1>
      <p>{t("parent.choices.always")}</p>
      <Form
        key={JSON.stringify(choices)}
        reset={false}
        fields={Object.entries(choices).map(([kind, on]) => ({ name: kind, label: t(`parent.choices.${kind}` as Key), type: "checkbox", value: on }))}
        submit={t("common.save")} done={reload}
        onSubmit={(v) => api("PUT", "messages/my/choices", v)}
      />
    </section>
  );
}
