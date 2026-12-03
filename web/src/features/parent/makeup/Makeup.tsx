import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Section } from "../../../components/ui";

type Offer = { id: string; day: string; start: string; room: string; teacher: string };
type Rights = {
  blocked: boolean;
  rights: { participant_id: string; child: string; course_cs: string; course_en: string; missed_day: string; mark: string; offers: Offer[] }[];
  booked: { id: string; child: string; day: string; start: string }[];
};

export function Makeup() {
  const { t, i18n } = useTranslation();
  const found = useGet<Rights>("school", "/my/makeup-rights");
  const book = useSend((body: { participant_id: string; offer_id: string }) => api("school", "/makeup-bookings", { body }));
  const cancel = useSend((id: string) => api("school", `/makeup-bookings/${id}/cancel`, { method: "POST" }));
  const data = found.data;
  return (
    <>
      {data?.blocked && <p className="error" role="alert">{t("errors.family_blocked")}</p>}
      <Section title={t("makeup.canBook")}>
        <ErrorText error={book.error ?? found.error} />
        {data?.rights.length === 0 && <p className="muted">{t("makeup.none")}</p>}
        {data?.rights.map((right) => (
          <div key={right.participant_id}>
            <h3>{right.child}: {i18n.language === "en" ? right.course_en : right.course_cs}</h3>
            <p>{t("makeup.missed", { day: right.missed_day, why: t(`marks.${right.mark}`) })}</p>
            {right.offers.length === 0 && <p className="muted">{t("makeup.noTimes")}</p>}
            <ul>
              {right.offers.map((o) => (
                <li key={o.id}>
                  {o.day} {o.start.slice(0, 5)}, {o.teacher}, {o.room}{" "}
                  <button type="button" disabled={data.blocked || book.isPending} onClick={() => book.mutate({ participant_id: right.participant_id, offer_id: o.id })}>{t("makeup.book")}</button>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </Section>
      <Section title={t("makeup.booked")}>
        {data?.booked.length === 0 && <p className="muted">{t("common.nothing")}</p>}
        <ul>
          {data?.booked.map((b) => (
            <li key={b.id}>
              {b.child}: {b.day} {b.start.slice(0, 5)}{" "}
              <button type="button" className="secondary" onClick={() => window.confirm(t("makeup.confirmCancel")) && cancel.mutate(b.id)}>{t("common.cancel")}</button>
            </li>
          ))}
        </ul>
        <ErrorText error={cancel.error} />
      </Section>
    </>
  );
}
