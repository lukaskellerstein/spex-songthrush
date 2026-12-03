import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useSend } from "../../../api/hooks";
import type { Lesson } from "../../../components/lessons";
import { ErrorText } from "../../../components/ui";

/** Excuse buttons for the parent's own children in a lesson still ahead. */
export function Excuse({ lesson }: { lesson: Lesson }) {
  const { t } = useTranslation();
  const send = useSend((id: string) => api("school", `/participants/${id}/excuse`, { method: "POST" }));
  if (lesson.state !== "planned" || lesson.started) return null;
  return (
    <>
      {lesson.students.filter((s) => !s.mark).map((s) => (
        <button type="button" key={s.participant_id} onClick={() => window.confirm(t(lesson.short_notice ? "excuse.confirmLate" : "excuse.confirm", { name: s.name })) && send.mutate(s.participant_id)}>
          {t("excuse.excuse", { name: s.name })}
        </button>
      ))}
      <ErrorText error={send.error} />
    </>
  );
}
