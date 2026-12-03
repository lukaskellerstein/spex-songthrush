import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Section } from "../../../components/ui";
import type { Me } from "../../../app/App";

type Family = { students: { id: string; name: string; photo_consent: boolean }[] };

export function Privacy({ me }: { me: Me }) {
  const { t } = useTranslation();
  const family = useGet<Family>("school", `/families/${me.family_id}`);
  // The box follows the click at once; a refused change puts it back.
  const [clicked, setClicked] = useState<Record<string, boolean>>({});
  const change = useSend(({ id, consent }: { id: string; consent: boolean }) =>
    api("school", `/students/${id}/photo-consent`, { method: "PUT", body: { consent } }).catch((error: unknown) => {
      setClicked({});
      throw error;
    }),
  );
  return (
    <>
      <Section title={t("privacy.photos")}>
        <p className="muted">{t("privacy.photosExplain")}</p>
        {family.data?.students.map((s) => (
          <label className="check" key={s.id}>
            <input type="checkbox" checked={clicked[s.id] ?? s.photo_consent} onChange={(e) => { setClicked({ ...clicked, [s.id]: e.target.checked }); change.mutate({ id: s.id, consent: e.target.checked }); }} />
            {s.name}
          </label>
        ))}
        <ErrorText error={change.error ?? family.error} />
      </Section>
      <Section title={t("privacy.download")}>
        <p className="muted">{t("privacy.downloadExplain")}</p>
        <a href="/api/school/my/export" download="songthrush.json">{t("privacy.downloadLink")}</a>
      </Section>
    </>
  );
}
