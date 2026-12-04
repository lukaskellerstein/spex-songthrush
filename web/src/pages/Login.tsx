import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, type Account } from "../api";
import { errorKey } from "../errors";
import { useLanguage, type Key } from "../i18n";

export function Login({ onSignedIn }: { onSignedIn: (account: Account) => void }) {
  const { t } = useLanguage();
  const [error, setError] = useState<Key | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      onSignedIn(
        await api<Account>("POST", "identity/login", {
          email: form.get("email"),
          password: form.get("password"),
        }),
      );
    } catch (caught) {
      setError(errorKey(caught));
    }
  }

  return (
    <main lang="cs">
      <h1>{t("staff.login.title")}</h1>
      <form onSubmit={submit}>
        <label>
          {t("staff.login.email")} <input name="email" type="email" required />
        </label>
        <label>
          {t("staff.login.password")} <input name="password" type="password" required />
        </label>
        <button>{t("staff.login.submit")}</button>
      </form>
      {error && <p role="alert">{t(error)}</p>}
      <p>
        <Link to="/parent">{t("staff.login.parentLink")}</Link>
      </p>
    </main>
  );
}
