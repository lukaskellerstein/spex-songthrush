/** Which messages the family gets (PRD A21). */
import { useState } from "react";

import { messages, type Preferences } from "../../api/messages";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { Check } from "../joining/fields";

const EMAILS = [
  "trial_invitation",
  "place_offer",
  "lesson_cancellation",
  "lesson_moved",
  "makeup_booking",
  "announcement",
] as const;

export function MessagesPage() {
  const { t } = useI18n();
  const { data, error } = useLoad(messages.preferences);
  return (
    <>
      <h1>{t("choices.title")}</h1>
      <p className="muted">{t("choices.always")}</p>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data && <Choices saved={data} />}
    </>
  );
}

function Choices({ saved }: { saved: Preferences }) {
  const { t } = useI18n();
  const [form, setForm] = useState(saved);
  const submit = useSubmit();
  const set = (change: Preferences) => {
    submit.touched();
    setForm(change);
  };
  return (
    <form
      aria-label={t("choices.title")}
      onSubmit={submit.onSubmit(async () => setForm(await messages.savePreferences(form)))}
    >
      <fieldset>
        <legend>{t("choices.email")}</legend>
        {EMAILS.map((category) => (
          <Check
            key={category}
            label={t(`message.kind.${category}`)}
            checked={form.email[category]}
            onChange={(on) => set({ ...form, email: { ...form.email, [category]: on } })}
          />
        ))}
      </fieldset>
      <fieldset>
        <legend>{t("choices.sms")}</legend>
        <Check
          label={t("choices.smsCancellation")}
          checked={form.sms.lesson_cancellation}
          onChange={(on) => set({ ...form, sms: { lesson_cancellation: on } })}
        />
      </fieldset>
      <button disabled={submit.busy}>{t("common.save")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}
