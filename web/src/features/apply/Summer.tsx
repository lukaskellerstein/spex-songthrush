import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { Me } from "../../app/App";
import { api } from "../../api/client";
import { useGet, useSend } from "../../api/hooks";
import { ErrorText, Form, Section, type Values } from "../../components/ui";
import { day } from "../parent/summer/format";
import { MySummer } from "../parent/summer/MySummer";

export type Offer = {
  id: string; name_cs: string; name_en: string; description_cs: string; description_en: string;
  first_day: string; last_day: string; start: string; end: string; min_age: number; max_age: number;
  min_children: number; price: number; free: number; decide_on: string; state: string; open: boolean;
};

/** Anybody may read what is on offer; a parent who is signed in books it here too. */
export function Summer({ me }: { me?: Me }) {
  const { t } = useTranslation();
  const offers = useGet<Offer[]>("school", "/public/summer");
  return (
    <>
      <h1>{t("nav.summer")}</h1>
      {offers.data?.length === 0 && <p className="muted">{t("summer.noCourse")}</p>}
      <ErrorText error={offers.error} />
      {me?.role === "parent" && <MySummer offers={offers.data ?? []} />}
      {offers.data?.map((c) => <About key={c.id} course={c} visitor={!me} />)}
    </>
  );
}

function About({ course, visitor }: { course: Offer; visitor: boolean }) {
  const { t, i18n } = useTranslation();
  const language = i18n.language === "en" ? "en" : "cs";
  const [sent, setSent] = useState(false);
  const send = useSend(
    (v: Values) => api("school", "/public/summer/sign-up", { body: { ...v, course_id: course.id, language } }),
    () => setSent(true),
  );
  const name = language === "en" ? course.name_en : course.name_cs;
  const description = language === "en" ? course.description_en : course.description_cs;
  return (
    <Section title={name}>
      {description && <p>{description}</p>}
      <ul>
        <li>{t("summer.when", { first: day(course.first_day, language), last: day(course.last_day, language), start: course.start, end: course.end })}</li>
        <li>{t("summer.ages", { min: course.min_age, max: course.max_age })}</li>
        <li>{t("summer.costs", { price: course.price })}</li>
        <li>{course.state === "cancelled" ? t("summerStates.cancelled") : course.free > 0 ? t("summer.free", { count: course.free }) : t("summer.full")}</li>
      </ul>
      {course.state !== "cancelled" && <p>{t("summer.rule", { min: course.min_children, day: day(course.decide_on, language), start: course.start })}</p>}
      {visitor && course.open && course.free > 0 && (sent ? <p className="ok">{t("summer.checkEmail")}</p> : (
        <>
          <p>{t("summer.signUpHelp")}</p>
          <Form
            fields={[
              { name: "contact_name", label: t("families.contactName") },
              { name: "email", label: t("common.email"), type: "email" },
              { name: "phone", label: t("common.phone"), required: false },
            ]}
            submit={t("summer.signUp")}
            onSubmit={(v) => send.mutate(v)}
            pending={send.isPending}
            error={send.error}
          />
        </>
      ))}
    </Section>
  );
}
