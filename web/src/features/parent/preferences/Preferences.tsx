import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Section } from "../../../components/ui";

export function Preferences() {
  const { t } = useTranslation();
  const found = useGet<Record<string, boolean>>("messages", "/my/preferences");
  // The box follows the click at once; a refused change puts it back.
  const [clicked, setClicked] = useState<Record<string, boolean>>({});
  const change = useSend((body: Record<string, boolean>) => api("messages", "/my/preferences", { method: "PUT", body }).catch((error: unknown) => {
    setClicked({});
    throw error;
  }));
  const set = (topic: string, on: boolean) => {
    setClicked((before) => ({ ...before, [topic]: on }));
    change.mutate({ [topic]: on });
  };
  return (
    <Section title={t("nav.preferences")}>
      <p className="muted">{t("preferences.always")}</p>
      {Object.entries(found.data ?? {}).map(([topic, on]) => (
        <label className="check" key={topic}>
          <input type="checkbox" name={topic} checked={clicked[topic] ?? on} onChange={(e) => set(topic, e.target.checked)} />
          {t(`topics.${topic}`)}
        </label>
      ))}
      <ErrorText error={change.error ?? found.error} />
    </Section>
  );
}
