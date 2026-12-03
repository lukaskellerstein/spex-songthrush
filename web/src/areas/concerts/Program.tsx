/** A concert as everyone who may see it sees it; the office adds what only it knows. */
import type { ReactNode } from "react";

import type { Concert } from "../../api/concerts";
import { formatDate } from "../../components/format";
import { useI18n } from "../../i18n";

export function ConcertCard({ concert, children }: { concert: Concert; children?: ReactNode }) {
  const { t, language } = useI18n();
  const title = `${concert.title}, ${formatDate(concert.date, language)}`;
  return (
    <section className="card" aria-label={title}>
      <h2>{title}</h2>
      <p>
        {t("concerts.where", {
          time: concert.start,
          minutes: concert.minutes,
          room: concert.room,
          building: concert.building,
        })}
      </p>
      {concert.status === "cancelled" && (
        <p>
          <strong>{t("concerts.cancelled")}</strong>
        </p>
      )}
      <ol>
        {concert.items.map((entry, index) => (
          <li key={index}>
            {entry.own ? <strong>{entry.student_name}</strong> : entry.student_name}: {entry.piece} (
            {entry.teacher_name})
            {entry.photo_consent !== undefined && (
              <span className="muted"> · {t(entry.photo_consent ? "concerts.photoYes" : "concerts.photoNo")}</span>
            )}
          </li>
        ))}
      </ol>
      {children}
    </section>
  );
}
