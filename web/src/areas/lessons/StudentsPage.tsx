/** A teacher's own students: name, the parents' phone and email, and the notes. */
import { lessons } from "../../api/lessons";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useI18n } from "../../i18n";

export function StudentsPage() {
  const { t, language } = useI18n();
  const { data, error } = useLoad(lessons.students);
  return (
    <>
      <h1>{t("students.title")}</h1>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data?.length === 0 && <p className="muted">{t("students.empty")}</p>}
      {data?.map((student) => (
        <section className="card" aria-label={student.name} key={student.student_id}>
          <h2>
            {student.name}
            {student.trial && " "}
            {student.trial && <span className="badge">{t("students.trial")}</span>}
          </h2>
          <p>
            <a href={`tel:${student.phone}`}>{student.phone}</a> ·{" "}
            <a href={`mailto:${student.email}`}>{student.email}</a>
          </p>
          {student.notes.length > 0 && (
            <ul>
              {student.notes.map((note, index) => (
                <li key={index}>
                  {formatDate(note.date, language)}: {note.note}
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </>
  );
}
