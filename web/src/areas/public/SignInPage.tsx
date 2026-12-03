import { useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router";

import { ApiError } from "../../api/client";
import { identity } from "../../api/identity";
import { HOME } from "../../auth/guards";
import { useSession } from "../../auth/session";
import { ErrorMessage } from "../../components/ErrorMessage";
import { Layout } from "../../components/Layout";
import { useI18n } from "../../i18n";

export function SignInPage() {
  const { user } = useSession();
  const { t } = useI18n();
  if (user) return <Navigate to={HOME[user.role]} replace />;
  return (
    <Layout languages>
      <h1>{t("signin.title")}</h1>
      <p>
        <Link to="/apply">{t("signin.apply")}</Link>
      </p>
      <div className="columns">
        <LinkRequest />
        <PasswordSignIn />
      </div>
    </Layout>
  );
}

function LinkRequest() {
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setSent(false);
    setError(null);
    try {
      await identity.requestLink(email);
      setSent(true);
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} aria-labelledby="parents">
      <h2 id="parents">{t("signin.parents")}</h2>
      <p>{t("signin.parentsHint")}</p>
      <label>
        {t("signin.email")}
        <input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
      </label>
      <button disabled={busy}>{t("signin.sendLink")}</button>
      {sent && <p role="status">{t("signin.linkSent")}</p>}
      <ErrorMessage error={error} />
    </form>
  );
}

function PasswordSignIn() {
  const { t } = useI18n();
  const { signedIn } = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      // The page then redirects to the user's own area.
      signedIn(await identity.signInWithPassword(email, password));
    } catch (e) {
      setError(e as ApiError);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} aria-labelledby="staff">
      <h2 id="staff">{t("signin.staff")}</h2>
      <label>
        {t("signin.email")}
        <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
      </label>
      <label>
        {t("signin.password")}
        <input
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>
      <button disabled={busy}>{t("signin.submit")}</button>
      <ErrorMessage error={error} />
    </form>
  );
}
