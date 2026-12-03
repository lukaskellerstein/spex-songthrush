import { ApiError } from "../api/client";
import { formatDate } from "./format";
import { dictionaries, useI18n, type MessageKey } from "../i18n";

interface BlockedRow {
  kind: "lesson" | "trial" | "makeup_time" | "offer" | "group" | "concert";
  date: string;
  start: string;
  teacher: string;
  room: string;
  course: string;
}

/** An edit refused because of what is booked ahead: what that is. */
function Blocked({ text, params }: { text: string; params: Record<string, unknown> }) {
  const { language, t } = useI18n();
  const rows = (params.lessons ?? []) as BlockedRow[];
  const more = Number(params.total ?? 0) - rows.length;
  return (
    <div role="alert" className="error">
      <p>{text}</p>
      <ul>
        {rows.map((row, index) => (
          <li key={index}>
            {[
              t(`blocked.${row.kind}`),
              `${formatDate(row.date, language)} ${row.start}`,
              row.course,
              row.teacher,
              row.room,
            ]
              .filter(Boolean)
              .join(", ")}
          </li>
        ))}
      </ul>
      {more > 0 && <p>{t("blocked.more", { count: more })}</p>}
    </div>
  );
}

/** A server error in plain words. */
export function ErrorMessage({ error }: { error: ApiError | null }) {
  const { language, t } = useI18n();
  if (!error) return null;
  const key = `error.${error.code}`;
  const known = key in dictionaries[language];
  const text = t(known ? (key as MessageKey) : "error.unknown", error.params);
  if (error.code === "change_blocked") return <Blocked text={text} params={error.params} />;
  return (
    <p role="alert" className="error">
      {text}
    </p>
  );
}
