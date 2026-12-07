// The summer course: booking and paying without signing in, and the family's bookings.
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api";
import { useLanguage, type Key } from "../i18n";
import { Act, Form, useData } from "../ui";
import { useDates } from "./Lessons";

interface Course {
  id: string; start: string; end: string; from: string; to: string;
  min_age: number; max_age: number; price: number; places_left: number;
}

// Billing learns of the held place a moment after the school made it.
async function startCard(booking: string): Promise<{ url: string }> {
  for (let tries = 0; ; tries++) {
    try {
      return await api<{ url: string }>("POST", `billing/public/summer/${booking}/card`);
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 404 || tries >= 20) throw error;
      await new Promise((resolve) => setTimeout(resolve, 500));
    }
  }
}

export function BookSummer() {
  const { t, language } = useLanguage();
  const date = useDates();
  const [courses, reload] = useData<Course[]>("school/public/summer");
  const [booking, setBooking] = useState<{ id: string; amount: number }>();
  const [result, setResult] = useState<"paid" | "failed">();

  const finish = (answer: string) => async () => {
    const done = await api<{ status: "paid" | "failed" }>(
      "POST", `billing/public/summer/${booking!.id}/finish`, { answer });
    setBooking(undefined);
    setResult(done.status);
    reload();
  };

  if (result === "paid") return <p role="status">{t("parent.summer.booked")}</p>;
  return (
    <section>
      <h1>{t("parent.summer.title")}</h1>
      <p><Link to="/parent/privacy">{t("parent.privacy.title")}</Link></p>
      {result === "failed" && <p role="alert">{t("parent.invoices.failed")}</p>}
      {booking ? (
        <p role="group">
          {booking.amount.toLocaleString(language)} CZK. {t("parent.summer.held")}{" "}
          {t("parent.invoices.test")}{" "}
          <Act label={t("parent.invoices.testPay")} run={finish("success")} />
          <Act label={t("parent.invoices.testDecline")} run={finish("declined")} />
        </p>
      ) : (
        <>
          {courses?.length === 0 && <p>{t("parent.summer.none")}</p>}
          {courses?.map((c) => (
            <article key={c.id}>
              <h2>{date(c.start)} – {date(c.end)}, {c.from}–{c.to}</h2>
              <p>
                {t("parent.summer.ages")}: {c.min_age}–{c.max_age}. {t("parent.summer.price")}:{" "}
                {c.price.toLocaleString(language)} CZK. {t("parent.summer.left")}: {c.places_left}
              </p>
              {c.places_left > 0 && (
                <Form
                  reset={false}
                  submit={t("parent.summer.pay")}
                  fields={[
                    { name: "parent_name", label: t("parent.apply.parentName") },
                    { name: "email", label: t("parent.signin.email"), type: "email" },
                    { name: "phone", label: t("parent.family.phone") },
                    { name: "first_name", label: t("parent.apply.firstName") },
                    { name: "last_name", label: t("parent.apply.lastName") },
                    { name: "birth_date", label: t("parent.apply.birthDate"), type: "date" },
                    { name: "privacy", label: t("parent.apply.privacy"), type: "checkbox" },
                  ]}
                  onSubmit={async (values) => {
                    const held = await api<{ booking_id: string; amount: number }>(
                      "POST", `school/public/summer/${c.id}/book`, { ...values, language });
                    const card = await startCard(held.booking_id);
                    setResult(undefined);
                    if (card.url) window.location.assign(card.url);
                    else setBooking({ id: held.booking_id, amount: held.amount });
                  }}
                />
              )}
            </article>
          ))}
        </>
      )}
    </section>
  );
}

interface Booking {
  id: string; child: string; start: string; end: string; from: string; to: string;
  amount: number; status: string;
}

export function MySummer() {
  const { t, language } = useLanguage();
  const date = useDates();
  const [items] = useData<Booking[]>("school/my/summer");
  return (
    <section>
      <h1>{t("parent.summer.title")}</h1>
      <p><Link to="/parent/summer">{t("parent.summer.book")}</Link></p>
      {items?.length === 0 && <p>{t("common.empty")}</p>}
      {items?.map((b) => (
        <article key={b.id}>
          <h2>{b.child}: {date(b.start)} – {date(b.end)}, {b.from}–{b.to}</h2>
          <p>{t(`parent.summer.status.${b.status}` as Key)}, {b.amount.toLocaleString(language)} CZK</p>
        </article>
      ))}
    </section>
  );
}
