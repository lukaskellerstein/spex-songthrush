import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, type Account } from "../api";
import { errorKey } from "../errors";
import { useLanguage, type Key } from "../i18n";

// The director manages office accounts, the office manages teacher accounts.
export function Accounts({ me }: { me: Account }) {
  const { t } = useLanguage();
  const role = me.role === "director" ? "office" : "teacher";
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [error, setError] = useState<Key | null>(null);
  const fail = (caught: unknown) => setError(errorKey(caught));

  const load = useCallback(
    () => api<Account[]>("GET", "identity/accounts").then(setAccounts, fail),
    [],
  );
  useEffect(() => void load(), [load]);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const element = event.currentTarget;
    const form = new FormData(element);
    try {
      await api("POST", "identity/accounts", {
        name: form.get("name"),
        email: form.get("email"),
        password: form.get("password"),
        role,
      });
      element.reset();
      setError(null);
      await load();
    } catch (caught) {
      fail(caught);
    }
  }

  const toggle = (account: Account) =>
    api("PATCH", `identity/accounts/${account.id}`, { active: !account.active }).then(load, fail);

  return (
    <section>
      <h1>{t(`staff.accounts.title.${role}`)}</h1>
      {error && <p role="alert">{t(error)}</p>}
      <table>
        <thead>
          <tr>
            <th>{t("staff.accounts.name")}</th>
            <th>{t("staff.login.email")}</th>
            <th>{t("staff.accounts.state")}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {accounts.map((account) => (
            <tr key={account.id}>
              <td>{account.name}</td>
              <td>{account.email}</td>
              <td>{t(account.active ? "staff.accounts.active" : "staff.accounts.disabled")}</td>
              <td>
                <button onClick={() => toggle(account)}>
                  {t(account.active ? "staff.accounts.disable" : "staff.accounts.enable")}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <h2>{t("staff.accounts.new")}</h2>
      <form onSubmit={create}>
        <label>
          {t("staff.accounts.name")} <input name="name" required />
        </label>
        <label>
          {t("staff.login.email")} <input name="email" type="email" required />
        </label>
        <label>
          {t("staff.login.password")} <input name="password" type="password" minLength={10} required />
        </label>
        <button>{t("staff.accounts.create")}</button>
      </form>
    </section>
  );
}
