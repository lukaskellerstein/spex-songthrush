import { useState } from "react";
import { Link } from "react-router";

import { joining, type ApplyOptions } from "../../api/joining";
import { useSession } from "../../auth/session";
import { ErrorMessage } from "../../components/ErrorMessage";
import { Layout } from "../../components/Layout";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { Check, ContactFields, emptyContacts, emptyWishes, TextField, WishFields, wishes } from "../joining/fields";

/** The public application form (no sign-in needed). */
export function ApplyPage() {
  const { t } = useI18n();
  const parent = useSession().user?.role === "parent";
  const { data, error } = useLoad(joining.applyOptions);
  const [sent, setSent] = useState(false);
  return (
    <Layout languages nav={parent ? [{ to: "/family", label: "nav.home" }] : []}>
      <h1>{t("apply.title")}</h1>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {sent ? (
        <>
          <p role="status">{t(parent ? "apply.sentSignedIn" : "apply.sent")}</p>
          <p>
            <Link to={parent ? "/family" : "/signin"}>{t(parent ? "apply.toFamily" : "apply.signIn")}</Link>
          </p>
          <button type="button" onClick={() => setSent(false)}>
            {t("apply.another")}
          </button>
        </>
      ) : (
        data && <ApplyForm options={data} onSent={() => setSent(true)} />
      )}
    </Layout>
  );
}

function ApplyForm({ options, onSent }: { options: ApplyOptions; onSent: () => void }) {
  const { t, language } = useI18n();
  const [forSelf, setForSelf] = useState(false);
  const [contacts, setContacts] = useState(emptyContacts);
  const [name, setName] = useState("");
  const [birthDate, setBirthDate] = useState("");
  const [wish, setWish] = useState(emptyWishes);
  const [consent, setConsent] = useState(false);
  const submit = useSubmit();
  return (
    <form
      aria-label={t("apply.title")}
      onSubmit={submit.onSubmit(async () => {
        await joining.apply({
          ...contacts,
          language,
          for_self: forSelf,
          student_name: forSelf ? null : name,
          birth_date: birthDate,
          photo_consent: consent,
          ...wishes(wish),
        });
        onSent();
      })}
    >
      <fieldset>
        <legend>{t("apply.who")}</legend>
        {[false, true].map((self) => (
          <label className="check" key={String(self)}>
            <input type="radio" name="who" checked={forSelf === self} onChange={() => setForSelf(self)} />
            {t(self ? "apply.self" : "apply.child")}
          </label>
        ))}
      </fieldset>
      <ContactFields value={contacts} onChange={setContacts} language={false} />
      {forSelf ? (
        <p className="muted">{t("apply.adultHint")}</p>
      ) : (
        <TextField label={t("apply.childName")} value={name} onChange={setName} />
      )}
      <TextField label={t("child.birthDate")} type="date" value={birthDate} onChange={setBirthDate} />
      <WishFields value={wish} onChange={setWish} instruments={options.instruments} courses={options.courses} />
      <Check label={t("child.photoConsent")} checked={consent} onChange={setConsent} />
      <button disabled={submit.busy}>{t("apply.send")}</button>
      <ErrorMessage error={submit.error} />
    </form>
  );
}
