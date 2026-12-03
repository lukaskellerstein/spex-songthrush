import { useCallback, useState } from "react";
import { Link, useNavigate } from "react-router";

import { joining } from "../../api/joining";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { ContactFields, emptyContacts, TextField } from "./fields";

/** The office's search through all families, and adding one by hand. */
export function FamiliesPage() {
  const { t } = useI18n();
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const load = useCallback(() => joining.families(query), [query]);
  const { data, error } = useLoad(load);
  return (
    <>
      <h1>{t("families.title")}</h1>
      <form
        role="search"
        aria-label={t("families.search")}
        onSubmit={(event) => {
          event.preventDefault();
          setQuery(text.trim());
        }}
      >
        <TextField label={t("families.searchFor")} type="search" required={false} value={text} onChange={setText} />
        <button>{t("families.search")}</button>
      </form>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data?.length === 0 && <p className="muted">{t("families.empty")}</p>}
      <ul className="rows" aria-label={t("families.title")}>
        {data?.map((family) => (
          <li key={family.id}>
            <span>
              <Link to={`/office/families/${family.id}`}>{family.name}</Link> · {family.email} · {family.phone}
              {family.students.length > 0 && <> · {family.students.join(", ")}</>}
              {family.status === "left" && <span className="error"> · {t("families.left")}</span>}
            </span>
          </li>
        ))}
      </ul>
      <NewFamilyForm />
    </>
  );
}

function NewFamilyForm() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const [form, setForm] = useState({ ...emptyContacts, name: "" });
  const submit = useSubmit();
  return (
    <form
      aria-label={t("families.new")}
      onSubmit={submit.onSubmit(async () => {
        const added = await joining.addFamily({ ...form, name: form.name.trim() || null });
        navigate(`/office/families/${added.family.id}`);
      })}
    >
      <h2>{t("families.new")}</h2>
      <TextField
        label={t("families.nameOptional")}
        required={false}
        value={form.name}
        onChange={(name) => setForm({ ...form, name })}
      />
      <ContactFields value={form} onChange={setForm} />
      <button disabled={submit.busy}>{t("families.add")}</button>
      <ErrorMessage error={submit.error} />
    </form>
  );
}
