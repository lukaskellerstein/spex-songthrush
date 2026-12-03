/** The children's lessons: notes, excusing, make-up lessons. */
import { useState } from "react";

import { lessons, type Entitlement, type FamilyLesson } from "../../api/lessons";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatDate, today } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { useCourseName } from "../joining/fields";

export function LessonsPage() {
  const { t } = useI18n();
  const { data, error, reload } = useLoad(lessons.mine);
  const now = today();
  const ahead = data?.lessons.filter((lesson) => !lesson.started && lesson.date >= now) ?? [];
  const past = data?.lessons.filter((lesson) => !ahead.includes(lesson)).reverse() ?? [];
  const card = (lesson: FamilyLesson) => (
    <LessonCard key={`${lesson.id} ${lesson.student_id}`} lesson={lesson} onChanged={reload} />
  );
  return (
    <>
      <h1>{t("myLessons.title")}</h1>
      <ErrorMessage error={error} />
      {data === null && !error && <p>{t("app.loading")}</p>}
      {data && (
        <>
          {data.blocked && (
            <p role="alert" className="error">
              {t("error.family_blocked")}
            </p>
          )}
          {data.entitlements.length > 0 && <h2>{t("myLessons.makeups")}</h2>}
          {data.entitlements.map((entitlement) => (
            <MakeupCard
              key={entitlement.lesson_id}
              entitlement={entitlement}
              blocked={data.blocked}
              onChanged={reload}
            />
          ))}
          <h2>{t("myLessons.upcoming")}</h2>
          {ahead.length === 0 && <p className="muted">{t("myLessons.none")}</p>}
          {ahead.map(card)}
          {past.length > 0 && (
            <>
              <h2>{t("myLessons.past")}</h2>
              {past.map(card)}
            </>
          )}
        </>
      )}
    </>
  );
}

function LessonCard({ lesson, onChanged }: { lesson: FamilyLesson; onChanged: () => Promise<void> }) {
  const { t, language } = useI18n();
  const courseName = useCourseName();
  const submit = useSubmit();
  const title = `${formatDate(lesson.date, language)} ${lesson.start}, ${lesson.student_name}`;

  function act(question: string, action: () => Promise<unknown>) {
    if (!window.confirm(question)) return;
    submit.run(async () => {
      try {
        await action();
      } finally {
        await onChanged(); // also after a refusal: the lesson may have changed
      }
    });
  }

  return (
    <section className="card" aria-label={title}>
      <h3>{title}</h3>
      <p>
        {courseName(lesson.course)} ({t("common.minutes", { minutes: lesson.minutes })}) · {lesson.teacher_name} ·{" "}
        {lesson.building}, {lesson.room}
      </p>
      {lesson.origin !== "regular" && <span className="badge">{t(`lesson.origin.${lesson.origin}`)}</span>}
      {lesson.status === "cancelled" && <p className="error">{t(`lesson.cancelledBy.${lesson.cancelled_by!}`)}</p>}
      {lesson.status === "scheduled" && lesson.mark && <p>{t(`mark.${lesson.mark}`)}</p>}
      {lesson.note && (
        <p>
          <strong>{t("lesson.note")}:</strong> {lesson.note}
        </p>
      )}
      <div className="actions">
        {lesson.can_excuse && (
          <button
            type="button"
            disabled={submit.busy}
            onClick={() =>
              act(t(lesson.excuse_in_time ? "myLessons.excuseConfirm" : "myLessons.excuseLateConfirm"), () =>
                lessons.excuse(lesson.id, lesson.student_id),
              )
            }
          >
            {t("myLessons.excuse")}
          </button>
        )}
        {lesson.can_cancel_booking && (
          <button
            type="button"
            disabled={submit.busy}
            onClick={() => act(t("myLessons.cancelBookingConfirm"), () => lessons.cancelBooking(lesson.id))}
          >
            {t("myLessons.cancelBooking")}
          </button>
        )}
      </div>
      <ErrorMessage error={submit.error} />
    </section>
  );
}

function MakeupCard({
  entitlement,
  blocked,
  onChanged,
}: {
  entitlement: Entitlement;
  blocked: boolean;
  onChanged: () => Promise<void>;
}) {
  const { t, language } = useI18n();
  const courseName = useCourseName();
  const [time, setTime] = useState("");
  const submit = useSubmit();
  const title = t("myLessons.makeupFor", {
    name: entitlement.student_name,
    course: courseName(entitlement.course),
    date: formatDate(entitlement.date, language),
  });
  return (
    <section className="card" aria-label={title}>
      <h3>{title}</h3>
      <p>
        {t(`myLessons.reason.${entitlement.reason}`)} {t("myLessons.until", {
          date: formatDate(entitlement.term_end, language),
        })}
      </p>
      {entitlement.times.length === 0 ? (
        <p className="muted">{t("myLessons.noTimes")}</p>
      ) : (
        <form
          aria-label={title}
          onSubmit={submit.onSubmit(async () => {
            try {
              await lessons.book(entitlement.lesson_id, time);
              setTime("");
            } finally {
              await onChanged(); // the time may have been taken meanwhile
            }
          })}
        >
          <label>
            {t("myLessons.time")}
            <select required value={time} onChange={(e) => setTime(e.target.value)}>
              <option value="">{t("common.choose")}</option>
              {entitlement.times.map((offered) => (
                <option key={offered.makeup_time_id} value={offered.makeup_time_id}>
                  {formatDate(offered.date, language)} {offered.start}, {offered.building}, {offered.room}
                </option>
              ))}
            </select>
          </label>
          <button disabled={submit.busy || blocked}>{t("myLessons.book")}</button>
        </form>
      )}
      {/* Outside the form: a refused booking may leave no time to show. */}
      <ErrorMessage error={submit.error} />
    </section>
  );
}
