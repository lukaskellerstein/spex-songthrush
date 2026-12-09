import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useSend } from "../../../api/hooks";
import { ErrorText, Form, Section, Table, type Values } from "../../../components/ui";
import type { Offer } from "../../apply/Summer";
import { day } from "./format";

type Booking = {
  id: string; course_id: string; child: string; name_cs: string; name_en: string; first_day: string;
  state: string; amount: number | null; price: number; can_give_up: boolean; decide_on: string;
};
type Mine = { children: { id: string; name: string; birth_date: string }[]; bookings: Booking[] };
type Payment = { state: string; confirmed: boolean };

export function MySummer({ offers }: { offers: Offer[] }) {
  const { t, i18n } = useTranslation();
  const language = i18n.language === "en" ? "en" : "cs";
  const returned = new URLSearchParams(window.location.search).get("payment");
  const payment = useQuery({
    queryKey: ["billing", `/summer/card-payments/${returned}`],
    queryFn: () => api<Payment>("billing", `/summer/card-payments/${returned}`),
    enabled: Boolean(returned),
  });
  // A paid place is confirmed a moment later: keep looking while one is only held.
  const mine = useQuery({
    queryKey: ["school", "/my/summer"],
    queryFn: () => api<Mine>("school", "/my/summer"),
    refetchInterval: (query) => (query.state.data?.bookings.some((b) => b.state === "held") ? 2000 : false),
  });
  const pay = useSend(async (booking: string) => {
    const { redirect_url } = await api<{ redirect_url: string }>("billing", `/summer/bookings/${booking}/card-payments`, { method: "POST" });
    window.location.assign(redirect_url);
  });
  const giveUp = useSend(async (b: Booking) => {
    if (window.confirm(t("summer.reallyGiveUp", { child: b.child, amount: b.amount }))) {
      await api("school", `/summer/bookings/${b.id}/give-up`, { method: "POST" });
    }
  });
  const failed = payment.data && ["failed", "cancelled"].includes(payment.data.state);
  return (
    <>
      {failed && <p className="error" role="alert">{t("summer.paymentFailed")}</p>}
      {Boolean(mine.data?.bookings.length) && (
        <Section title={t("summer.myBookings")}>
          <Table rows={mine.data!.bookings} columns={[
            [t("apply.childName"), (b) => b.child],
            [t("summer.course"), (b) => `${language === "en" ? b.name_en : b.name_cs}, ${day(b.first_day, language)}`],
            [t("timetable.state"), (b) => t(`summerBookingStates.${b.state}`)],
            [t("summer.money"), (b) => (b.amount ? `${b.amount} Kč` : "")],
            ["", (b) => (
              <>
                {b.state === "held" && (
                  <>
                    <p className="muted">{t("summer.held")}</p>
                    <button type="button" disabled={pay.isPending} onClick={() => pay.mutate(b.id)}>{t("summer.payByCard", { price: b.price })}</button>
                  </>
                )}
                {b.can_give_up && <button type="button" className="secondary" disabled={giveUp.isPending} onClick={() => giveUp.mutate(b)}>{t("summer.giveUp")}</button>}
                {b.state === "booked" && !b.can_give_up && <span className="muted">{t("summer.noGiveUp", { day: day(b.decide_on, language) })}</span>}
              </>
            )],
          ]} />
          <ErrorText error={giveUp.error} />
        </Section>
      )}
      {offers.filter((c) => c.open).map((c) => <Book key={c.id} course={c} children={mine.data?.children} pay={pay.mutateAsync} />)}
      <ErrorText error={pay.error ?? mine.error} />
    </>
  );
}

function Book({ course, children, pay }: { course: Offer; children: Mine["children"] | undefined; pay: (booking: string) => Promise<unknown> }) {
  const { t, i18n } = useTranslation();
  const [chosen, setChosen] = useState("");
  const book = useSend(async (body: object) => {
    const { booking_id } = await api<{ booking_id: string }>("school", `/summer/courses/${course.id}/bookings`, { body });
    await pay(booking_id);
  });
  if (!children) return null;
  const adding = chosen === "new" || children.length === 0;
  const name = i18n.language === "en" ? course.name_en : course.name_cs;
  return (
    <Section title={t("summer.bookFor", { course: name })}>
      {course.free === 0 && <p className="error">{t("summer.full")}</p>}
      {children.length > 0 && (
        <label>
          {t("summer.whichChild")}
          <select name="child" value={chosen} onChange={(e) => setChosen(e.target.value)}>
            <option value="">—</option>
            {children.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            <option value="new">{t("summer.otherChild")}</option>
          </select>
        </label>
      )}
      {adding ? (
        <Form
          fields={[
            { name: "child_name", label: t("apply.childName") },
            { name: "birth_date", label: t("families.birthDate"), type: "date" },
            { name: "photo_consent", label: t("summer.photoConsent"), type: "checkbox" },
          ]}
          submit={t("summer.bookAndPay", { price: course.price })}
          onSubmit={(v: Values) => book.mutate(v)}
          pending={book.isPending}
        />
      ) : (
        <button type="button" disabled={!chosen || book.isPending} onClick={() => book.mutate({ student_id: chosen })}>
          {t("summer.bookAndPay", { price: course.price })}
        </button>
      )}
      <ErrorText error={book.error} />
    </Section>
  );
}
