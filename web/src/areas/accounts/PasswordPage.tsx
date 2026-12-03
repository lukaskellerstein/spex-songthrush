/** Staff change their own password. */
import { useState } from "react";

import { identity } from "../../api/identity";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { TextField } from "../joining/fields";

const empty = { current: "", password: "" };

export function PasswordPage() {
  const { t } = useI18n();
  const [form, setForm] = useState(empty);
  const submit = useSubmit();
  const set = (change: Partial<typeof form>) => {
    submit.touched();
    setForm({ ...form, ...change });
  };
  // Here the code that means "wrong email or password" at sign-in is about the current one.
  const wrong = submit.error?.code === "invalid_credentials";
  return (
    <>
      <h1>{t("password.title")}</h1>
      <p className="muted">{t("password.hint")}</p>
      <form
        aria-label={t("password.title")}
        onSubmit={submit.onSubmit(async () => {
          await identity.changeOwnPassword(form.current, form.password);
          setForm(empty);
        })}
      >
        <TextField
          label={t("password.current")}
          type="password"
          autoComplete="current-password"
          value={form.current}
          onChange={(current) => set({ current })}
        />
        <TextField
          label={t("password.new")}
          type="password"
          autoComplete="new-password"
          value={form.password}
          onChange={(password) => set({ password })}
        />
        <p className="muted">{t("accounts.passwordHint")}</p>
        <button disabled={submit.busy}>{t("password.save")}</button>
        {submit.done && <p role="status">{t("password.changed")}</p>}
        {wrong ? (
          <p role="alert" className="error">
            {t("password.wrongCurrent")}
          </p>
        ) : (
          <ErrorMessage error={submit.error} />
        )}
      </form>
    </>
  );
}
