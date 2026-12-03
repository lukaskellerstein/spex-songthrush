import { useCallback, useState } from "react";
import { useParams } from "react-router";

import { joining, type Family, type FamilyDetail, type Student } from "../../api/joining";
import { INSTRUMENTS } from "../../api/school";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, formatMomentDate } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { ApplicationCard, loadSetup, type Setup } from "./ApplicationCard";
import { Check, ContactFields, emptyWishes, TextField, WishFields, wishes } from "./fields";
import { OfficePlaces } from "./Placements";

export function FamilyDetailPage() {
  const { t } = useI18n();
  const id = useParams().familyId!;
  const load = useCallback(() => joining.family(id), [id]);
  const detail = useLoad(load);
  const setup = useLoad(loadSetup);
  const error = detail.error ?? setup.error;
  // The setup too: offering, withdrawing and leaving change the groups' free places.
  const reload = async () => {
    await Promise.all([detail.reload(), setup.reload()]);
  };
  return (
    <>
      <ErrorMessage error={error} />
      {detail.data === null && !error && <p>{t("app.loading")}</p>}
      {detail.data && (
        <Detail key={id} detail={detail.data} setup={setup.data} onChanged={reload} />
      )}
    </>
  );
}

function Detail({
  detail,
  setup,
  onChanged,
}: {
  detail: FamilyDetail;
  setup: Setup | null;
  onChanged: () => Promise<void>;
}) {
  const { t, language } = useI18n();
  const { family, students, applications } = detail;
  const status = useSubmit();
  const left = family.status === "left";

  function toggle() {
    if (!left && !window.confirm(t("families.leaveConfirm", { name: family.name }))) return;
    status.run(async () => {
      await (left ? joining.markReturned : joining.markLeft)(family.id);
      await onChanged();
    });
  }

  return (
    <>
      <h1>{family.name}</h1>
      <p>
        {left
          ? t("families.leftOn", { date: formatMomentDate(family.left_at!, language) })
          : t("families.active")}
      </p>
      <button type="button" className="secondary" disabled={status.busy} onClick={toggle}>
        {t(left ? "families.return" : "families.leave")}
      </button>
      <ErrorMessage error={status.error} />
      <h2>{t("family.contacts")}</h2>
      <FamilyForm family={family} onSaved={onChanged} />
      <h2>{t("family.children")}</h2>
      {students.map((student) => (
        <details className="card" key={student.id}>
          <summary>
            {student.name} · {t("child.born", { date: formatDate(student.birth_date, language) })}
          </summary>
          <ChildForm familyId={family.id} student={student} onSaved={onChanged} />
        </details>
      ))}
      {!left && (
        <details className="card">
          <summary>{t("child.new")}</summary>
          <ChildForm familyId={family.id} onSaved={onChanged} />
        </details>
      )}
      <OfficePlaces places={detail.enrolments ?? []} setup={setup} onChanged={onChanged} />
      <h2>{t("family.applications")}</h2>
      {applications.length === 0 && <p className="muted">{t("applications.empty")}</p>}
      {applications.map((application) => (
        <ApplicationCard key={application.id} application={application} setup={setup} onChanged={onChanged} />
      ))}
      {!left && students.length > 0 && setup && (
        <details className="card">
          <summary>{t("applications.new")}</summary>
          <NewApplicationForm familyId={family.id} students={students} setup={setup} onSaved={onChanged} />
        </details>
      )}
    </>
  );
}

function FamilyForm({ family, onSaved }: { family: Family; onSaved: () => Promise<void> }) {
  const { t } = useI18n();
  const { name, parent_name, email, phone, language, address } = family;
  const [form, setForm] = useState({ name, parent_name, email, phone, language, address });
  const submit = useSubmit();
  const change = (value: typeof form) => {
    submit.touched();
    setForm(value);
  };
  return (
    <form
      aria-label={t("family.contacts")}
      onSubmit={submit.onSubmit(async () => {
        await joining.saveFamily(family.id, form);
        await onSaved();
      })}
    >
      <TextField label={t("families.name")} value={form.name} onChange={(name) => change({ ...form, name })} />
      <ContactFields value={form} onChange={change} />
      <button disabled={submit.busy}>{t("common.save")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}

/** Edits `student`, or adds a child when there is none. */
function ChildForm({
  familyId,
  student,
  onSaved,
}: {
  familyId: string;
  student?: Student;
  onSaved: () => Promise<void>;
}) {
  const { t } = useI18n();
  const empty = { name: "", birth_date: "", photo_consent: false, adult_self: false };
  const [form, setForm] = useState(student ?? empty);
  const submit = useSubmit();
  const change = (value: Partial<typeof empty>) => {
    submit.touched();
    setForm({ ...form, ...value });
  };
  return (
    <form
      aria-label={student?.name ?? t("child.new")}
      onSubmit={submit.onSubmit(async () => {
        const { name, birth_date, photo_consent, adult_self } = form;
        if (student) await joining.saveChild(student.id, { name, birth_date, photo_consent });
        else {
          await joining.addChild(familyId, { name, birth_date, photo_consent, adult_self });
          setForm(empty);
        }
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
      {!student && (
        <Check label={t("child.adultSelf")} checked={form.adult_self} onChange={(adult_self) => change({ adult_self })} />
      )}
      <button disabled={submit.busy}>{t(student ? "common.save" : "child.add")}</button>
      {submit.done && <p role="status">{t("common.saved")}</p>}
      <ErrorMessage error={submit.error} />
    </form>
  );
}

function NewApplicationForm({
  familyId,
  students,
  setup,
  onSaved,
}: {
  familyId: string;
  students: Student[];
  setup: Setup;
  onSaved: () => Promise<void>;
}) {
  const { t } = useI18n();
  const [studentId, setStudentId] = useState("");
  const [wish, setWish] = useState(emptyWishes);
  const submit = useSubmit();
  return (
    <form
      aria-label={t("applications.new")}
      onSubmit={submit.onSubmit(async () => {
        await joining.addApplication(familyId, { student_id: studentId, ...wishes(wish) });
        setStudentId("");
        setWish(emptyWishes);
        await onSaved();
      })}
    >
      <label>
        {t("applications.student")}
        <select required value={studentId} onChange={(e) => setStudentId(e.target.value)}>
          <option value="">{t("common.choose")}</option>
          {students.map((student) => (
            <option key={student.id} value={student.id}>
              {student.name}
            </option>
          ))}
        </select>
      </label>
      <WishFields
        value={wish}
        onChange={setWish}
        instruments={INSTRUMENTS}
        courses={setup.courses.filter((c) => c.kind === "group")}
      />
      <button disabled={submit.busy}>{t("applications.add")}</button>
      <ErrorMessage error={submit.error} />
    </form>
  );
}
