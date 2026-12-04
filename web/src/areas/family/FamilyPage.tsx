import { useState } from "react";
import { Link } from "react-router";

import { joining, type Application, type Family, type Student } from "../../api/joining";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { Welcome } from "../../components/Welcome";
import { useI18n } from "../../i18n";
import { Details } from "../joining/details";
import { Check, ContactFields, TextField, useCourseName } from "../joining/fields";
import { PlaceSummary } from "../joining/Placements";
import { Reenrolments } from "./Reenrolments";

/** A parent's own family: applications and offers, contacts, children. */
export function FamilyPage() {
  const { t, language } = useI18n();
  const { data, error, reload } = useLoad(joining.myFamily);
  return (
    <>
      <Welcome title="family.title" />
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data && (
        <>
          <Reenrolments onChanged={reload} />
          {!!data.enrolments?.length && (
            <>
              <h2>{t("family.places")}</h2>
              {data.enrolments.map((place) => (
                <section className="card" aria-label={`${place.student_name}, ${t("family.places")}`} key={place.id}>
                  {/* One pupil may have several courses, and a confirmed place of the next term. */}
                  <h3>
                    {place.student_name}: {language === "cs" ? place.course.name_cs : place.course.name_en},{" "}
                    {t("years.term", { number: place.term.number })}
                  </h3>
                  <PlaceSummary place={place} />
                </section>
              ))}
            </>
          )}
          <h2>{t("family.applications")}</h2>
          {data.applications.length === 0 && <p className="muted">{t("family.noApplications")}</p>}
          {data.applications.map((application) => (
            <ApplicationCard key={application.id} application={application} onChanged={reload} />
          ))}
          <p>
            <Link to="/apply">{t("family.apply")}</Link>
          </p>
          <h2>{t("family.children")}</h2>
          {data.students.map((student) => (
            <ChildForm key={student.id} student={student} onSaved={reload} />
          ))}
          <h2>{t("family.contacts")}</h2>
          <ContactsForm family={data.family} onSaved={reload} />
          <h2>{t("family.data")}</h2>
          <p>{t("family.dataHint")}</p>
          <p>
            {/* A plain link: the server answers with a file to save. */}
            <a href="/api/school/family/export">{t("family.download")}</a>
          </p>
        </>
      )}
    </>
  );
}

function ApplicationCard({ application, onChanged }: { application: Application; onChanged: () => Promise<void> }) {
  const { t } = useI18n();
  const courseName = useCourseName();
  const submit = useSubmit();
  const offer = application.offer?.status === "open" ? application.offer : null;
  const title = `${application.student.name}: ${courseName(application.course, application.instrument)}`;

  function answer(action: (id: string) => Promise<unknown>) {
    submit.run(async () => {
      try {
        await action(offer!.id);
      } finally {
        await onChanged(); // also after a refusal: the offer may have been withdrawn
      }
    });
  }

  return (
    <section className="card" aria-label={title}>
      <h3>{title}</h3>
      <p>{t(`status.${application.status}`)}</p>
      <Details application={application} />
      {offer && (
        <div className="actions">
          <button type="button" disabled={submit.busy} onClick={() => answer(joining.accept)}>
            {t("family.accept")}
          </button>
          <button
            type="button"
            disabled={submit.busy}
            onClick={() => {
              if (window.confirm(t("family.declineConfirm"))) answer(joining.decline);
            }}
          >
            {t("family.decline")}
          </button>
        </div>
      )}
      <ErrorMessage error={submit.error} />
    </section>
  );
}

function ChildForm({ student, onSaved }: { student: Student; onSaved: () => Promise<void> }) {
  const { t } = useI18n();
  const [form, setForm] = useState({
    name: student.name,
    birth_date: student.birth_date,
    photo_consent: student.photo_consent,
  });
  const submit = useSubmit();
  const change = (value: Partial<typeof form>) => {
    submit.touched();
    setForm({ ...form, ...value });
  };
  return (
    <form
      aria-label={student.name}
      onSubmit={submit.onSubmit(async () => {
        await joining.saveMyChild(student.id, form);
        await onSaved();
      })}
    >
      <TextField label={t("child.name")} value={form.name} onChange={(name) => change({ name })} />
      <TextField
        label={t("child.birthDate")}
        type="date"
        value={form.birth_date}
        onChange={(birth_date) => change({ birth_date })}
      />
      <Check
        label={t("child.photoConsent")}
        checked={form.photo_consent}
        onChange={(photo_consent) => change({ photo_consent })}
      />
      <button disabled={submit.busy}>{t("common.save")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}

function ContactsForm({ family, onSaved }: { family: Family; onSaved: () => Promise<void> }) {
  const { t, setLanguage } = useI18n();
  const { parent_name, email, phone, language, address } = family;
  const [form, setForm] = useState({ parent_name, email, phone, language, address });
  const submit = useSubmit();
  return (
    <form
      aria-label={t("family.contacts")}
      onSubmit={submit.onSubmit(async () => {
        await joining.saveContacts(form);
        // The page follows a language the parent has just chosen.
        if (form.language !== family.language) setLanguage(form.language);
        await onSaved();
      })}
    >
      <ContactFields
        value={form}
        onChange={(value) => {
          submit.touched();
          setForm(value);
        }}
      />
      <p className="muted">{t("family.emailHint")}</p>
      <button disabled={submit.busy}>{t("common.save")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}
