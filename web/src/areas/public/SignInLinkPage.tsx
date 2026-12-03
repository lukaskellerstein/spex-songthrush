import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { ApiError } from "../../api/client";
import { identity } from "../../api/identity";
import { HOME } from "../../auth/guards";
import { useSession } from "../../auth/session";
import { ErrorMessage } from "../../components/ErrorMessage";
import { Layout } from "../../components/Layout";
import { useI18n } from "../../i18n";

/**
 * Where the emailed link leads. The link is used only when the button is pressed, so
 * mail scanners that open links do not spend it.
 */
export function SignInLinkPage() {
  const { t } = useI18n();
  const { signedIn } = useSession();
  const navigate = useNavigate();
  const token = new URLSearchParams(useLocation().hash.slice(1)).get("token");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(token ? null : new ApiError(401, "link_invalid"));

  async function signIn() {
    setBusy(true);
    setError(null);
    try {
      const user = await identity.signInWithLink(token!);
      signedIn(user);
      navigate(HOME[user.role], { replace: true }); // also drops the token from history
    } catch (e) {
      setError(e as ApiError);
      setBusy(false);
    }
  }

  return (
    <Layout languages>
      <h1>{t("signin.linkTitle")}</h1>
      {token && (
        <>
          <p>{t("signin.linkHint")}</p>
          <button onClick={signIn} disabled={busy}>
            {t("signin.submit")}
          </button>
        </>
      )}
      <ErrorMessage error={error} />
      {error && (
        <p>
          <Link to="/signin">{t(error.code === "link_invalid" ? "signin.newLink" : "signin.back")}</Link>
        </p>
      )}
    </Layout>
  );
}
