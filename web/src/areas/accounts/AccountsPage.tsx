import { useCallback, useEffect, useState, type FormEvent } from "react";

import { ApiError } from "../../api/client";
import { identity, type Account, type Role, type StaffRole } from "../../api/identity";
import { useSession } from "../../auth/session";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useI18n } from "../../i18n";

/** Which accounts each role creates and manages (the server enforces it). */
const MANAGES: Record<Role, StaffRole[]> = {
  director: ["office", "teacher"],
  office: ["teacher"],
  teacher: [],
  parent: [],
};

export function AccountsPage() {
  const { t } = useI18n();
  const { user } = useSession();
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [notice, setNotice] = useState("");
  const [resetting, setResetting] = useState<Account | null>(null);

  const load = useCallback(async () => {
    try {
      setAccounts(await identity.accounts());
    } catch (e) {
      setError(e as ApiError);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function setActive(account: Account, active: boolean) {
    if (!active && !window.confirm(t("accounts.deactivateConfirm", { name: account.name }))) return;
    setError(null);
    setNotice("");
    try {
      await identity.setActive(account.id, active);
      await load();
    } catch (e) {
      setError(e as ApiError);
    }
  }

  return (
    <>
      <h1>{t("accounts.title")}</h1>
      <ErrorMessage error={error} />
      {notice && <p role="status">{notice}</p>}
      {accounts === null && !error && <p>{t("app.loading")}</p>}
      {accounts?.length === 0 && <p className="muted">{t("accounts.empty")}</p>}
      {accounts && accounts.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>{t("accounts.name")}</th>
              <th>{t("signin.email")}</th>
              <th>{t("accounts.role")}</th>
              <th>{t("accounts.state")}</th>
              <th>{t("accounts.actions")}</th>
            </tr>
          </thead>
          <tbody>
            {accounts.map((account) => (
              <tr key={account.id}>
                <td data-label={t("accounts.name")}>{account.name}</td>
                <td data-label={t("signin.email")}>{account.email}</td>
                <td data-label={t("accounts.role")}>{t(`role.${account.role}`)}</td>
                <td data-label={t("accounts.state")}>
                  {t(account.active ? "accounts.active" : "accounts.inactive")}
                </td>
                <td className="actions">
                  <button type="button" onClick={() => setActive(account, !account.active)}>
                    {t(account.active ? "accounts.deactivate" : "accounts.activate")}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setNotice("");
                      setResetting(account);
                    }}
                  >
                    {t("accounts.setPassword")}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {resetting && (
        <PasswordForm
          key={resetting.id}
          account={resetting}
          onClose={() => setResetting(null)}
          onDone={() => {
            setNotice(t("accounts.passwordSet", { name: resetting.name }));
            setResetting(null);
          }}
        />
      )}
      <NewAccount
        roles={user ? MANAGES[user.role] : []}
        onCreated={(account) => {
          setNotice(t("accounts.created", { email: account.email }));
          load();
        }}
      />
    </>
  );
}

function PasswordForm({ account, onDone, onClose }: { account: Account; onDone: () => void; onClose: () => void }) {
  const { t } = useI18n();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<ApiError | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await identity.setPassword(account.id, password);
      onDone();
    } catch (e) {
      setError(e as ApiError);
    }
  }

  return (
    <form onSubmit={submit}>
      <label>
        {t("accounts.newPassword", { name: account.name })}
        <input
          type="password"
          autoComplete="new-password"
          autoFocus
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>
      <p className="muted">{t("accounts.passwordHint")}</p>
      <div className="actions">
        <button>{t("accounts.save")}</button>
        <button type="button" onClick={onClose}>
          {t("accounts.cancel")}
        </button>
      </div>
      <ErrorMessage error={error} />
    </form>
  );
}

function NewAccount({ roles, onCreated }: { roles: StaffRole[]; onCreated: (account: Account) => void }) {
  const { t } = useI18n();
  const empty = { name: "", email: "", password: "", role: roles[0] };
  const [form, setForm] = useState(empty);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onCreated(await identity.createAccount(form));
      setForm(empty);
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} aria-labelledby="new-account">
      <h2 id="new-account">{t("accounts.new")}</h2>
      <label>
        {t("accounts.name")}
        <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
      </label>
      <label>
        {t("signin.email")}
        <input
          type="email"
          autoComplete="off"
          required
          value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })}
        />
      </label>
      <label>
        {t("accounts.role")}
        <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as StaffRole })}>
          {roles.map((role) => (
            <option key={role} value={role}>
              {t(`role.${role}`)}
            </option>
          ))}
        </select>
      </label>
      <label>
        {t("signin.password")}
        <input
          type="password"
          autoComplete="new-password"
          required
          value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })}
        />
      </label>
      <p className="muted">{t("accounts.passwordHint")}</p>
      <button disabled={busy}>{t("accounts.create")}</button>
      <ErrorMessage error={error} />
    </form>
  );
}
