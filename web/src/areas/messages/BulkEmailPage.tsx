/** One email to the parents of a teacher's students, of a course, of everyone who learns
 *  an instrument, or of the whole school. */
import { useCallback, useRef, useState } from "react";

import { ApiError } from "../../api/client";
import { messages, newId, type Target, type To } from "../../api/messages";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n, type MessageKey } from "../../i18n";
import { TextField } from "../joining/fields";

const empty = {
  to: "school" as To,
  target_id: "",
  instrument: "",
  subject_cs: "",
  body_cs: "",
  subject_en: "",
  body_en: "",
};

export function BulkEmailPage() {
  const { t } = useI18n();
  const targets = useLoad(messages.targets);
  const [form, setForm] = useState(empty);
  const [sent, setSent] = useState<number | null>(null);
  const submit = useSubmit();
  // One id for one written email: pressing again after a lost answer sends nothing twice.
  const id = useRef(newId());
  const set = (change: Partial<typeof form>) => {
    submit.touched();
    setSent(null);
    id.current = newId();
    setForm((old) => ({ ...old, ...change }));
  };

  const chosen =
    form.to === "school" || (form.to === "instrument" ? form.instrument : form.target_id) !== "";
  const target = useCallback(
    (): Target => ({
      to: form.to,
      target_id: form.target_id || null,
      ...(form.to === "instrument" && { instrument: form.instrument }),
    }),
    [form.to, form.target_id, form.instrument],
  );
  const loadCounts = useCallback(
    () => (chosen ? messages.preview(target()) : Promise.resolve(null)),
    [chosen, target],
  );
  const counts = useLoad(loadCounts);
  const english = (counts.data?.english ?? 0) > 0;
  const options = form.to === "teacher" ? targets.data?.teachers : targets.data?.courses;

  async function send() {
    const aimed = target();
    // Counted again at the press, so that the question is about what will happen.
    const now = await messages.preview(aimed);
    if (now.recipients === 0) throw new ApiError(409, "no_recipients");
    if (!window.confirm(t("bulk.confirm", { subject: form.subject_cs, count: now.recipients }))) return;
    const answer = await messages.send({
      ...aimed,
      id: id.current,
      subject_cs: form.subject_cs,
      body_cs: form.body_cs,
      subject_en: form.subject_en.trim() || null,
      body_en: form.body_en.trim() || null,
    });
    id.current = newId();
    setForm(empty);
    setSent(answer.recipients);
  }

  return (
    <>
      <h1>{t("bulk.title")}</h1>
      <p className="muted">{t("bulk.hint")}</p>
      <ErrorMessage error={targets.error} />
      <form
        className="wide"
        aria-label={t("bulk.title")}
        onSubmit={(event) => {
          event.preventDefault();
          setSent(null);
          submit.run(send);
        }}
      >
        <label>
          {t("bulk.to")}
          <select
            value={form.to}
            onChange={(e) => set({ to: e.target.value as To, target_id: "", instrument: "" })}
          >
            <option value="school">{t("bulk.to.school")}</option>
            <option value="teacher">{t("bulk.to.teacher")}</option>
            <option value="course">{t("bulk.to.course")}</option>
            <option value="instrument">{t("bulk.to.instrument")}</option>
          </select>
        </label>
        {form.to === "instrument" && (
          <label>
            {t("bulk.instrument")}
            <select required value={form.instrument} onChange={(e) => set({ instrument: e.target.value })}>
              <option value="">{t("common.choose")}</option>
              {targets.data?.instruments.map((code) => (
                <option key={code} value={code}>
                  {t(`instrument.${code}` as MessageKey)}
                </option>
              ))}
            </select>
          </label>
        )}
        {(form.to === "teacher" || form.to === "course") && (
          <label>
            {t(form.to === "teacher" ? "bulk.teacher" : "bulk.course")}
            <select required value={form.target_id} onChange={(e) => set({ target_id: e.target.value })}>
              <option value="">{t("common.choose")}</option>
              {options?.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <ErrorMessage error={counts.error} />
        {counts.data && (
          <p aria-live="polite">
            <strong>{t("bulk.counts", { ...counts.data })}</strong>
          </p>
        )}
        <TextField label={t("bulk.subjectCs")} value={form.subject_cs} onChange={(subject_cs) => set({ subject_cs })} />
        <label>
          {t("bulk.bodyCs")}
          <textarea
            required
            rows={8}
            maxLength={10000}
            value={form.body_cs}
            onChange={(e) => set({ body_cs: e.target.value })}
          />
        </label>
        <p className="muted">{t(english ? "bulk.englishNeeded" : "bulk.englishOptional")}</p>
        <TextField
          label={t("bulk.subjectEn")}
          required={english}
          value={form.subject_en}
          onChange={(subject_en) => set({ subject_en })}
        />
        <label>
          {t("bulk.bodyEn")}
          <textarea
            required={english}
            rows={8}
            maxLength={10000}
            value={form.body_en}
            onChange={(e) => set({ body_en: e.target.value })}
          />
        </label>
        <button disabled={submit.busy}>{t("bulk.send")}</button>
        {sent !== null && <p role="status">{t("bulk.sent", { count: sent })}</p>}
        <ErrorMessage error={submit.error} />
      </form>
    </>
  );
}
