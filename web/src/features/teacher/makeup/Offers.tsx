import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Form, Section, Table, type Field, type Values } from "../../../components/ui";
import type { Me } from "../../../app/App";

type Offer = { id: string; teacher: string; room: string; day: string; start: string; minutes: number; state: string };
type Named = { id: string; name: string };

export function Offers({ me }: { me: Me }) {
  const { t } = useTranslation();
  const office = me.role !== "teacher";
  const offers = useGet<Offer[]>("school", "/makeup-offers");
  const rooms = useGet<Named[]>("school", "/rooms");
  const teachers = useGet<Named[]>("school", "/teachers", office);
  const [round, setRound] = useState(0);
  const add = useSend((v: Values) => api("school", "/makeup-offers", { body: { ...v, minutes: Number(v.minutes), teacher_id: v.teacher_id || null } }), () => setRound((n) => n + 1));
  const withdraw = useSend((id: string) => api("school", `/makeup-offers/${id}/withdraw`, { method: "POST" }));
  const pairs = (rows?: Named[]): [string, string][] => rows?.map((r) => [r.id, r.name]) ?? [];
  const fields: Field[] = [
    ...(office ? [{ name: "teacher_id", label: t("accounts.teacher"), type: "select", options: pairs(teachers.data) } as Field] : []),
    { name: "room_id", label: t("timetable.room"), type: "select", options: pairs(rooms.data) },
    { name: "day", label: t("setup.day"), type: "date" },
    { name: "start", label: t("setup.from"), type: "time" },
    { name: "minutes", label: t("setup.minutes"), type: "select", options: [["30", "30"], ["45", "45"], ["60", "60"]] },
  ];
  return (
    <>
      <Section title={t("nav.makeupOffers")}>
        <Table rows={offers.data} columns={[
          [t("accounts.teacher"), (o) => o.teacher],
          [t("setup.day"), (o) => `${o.day} ${o.start.slice(0, 5)} (${o.minutes} min)`],
          [t("timetable.room"), (o) => o.room],
          [t("timetable.state"), (o) => t(`offerStates.${o.state}`)],
          ["", (o) => o.state === "free" && <button type="button" className="link" onClick={() => withdraw.mutate(o.id)}>{t("makeup.withdraw")}</button>],
        ]} />
        <ErrorText error={withdraw.error ?? offers.error} />
      </Section>
      <Section title={t("makeup.newOffer")}>
        <Form key={round} fields={fields} submit={t("common.save")} onSubmit={(v) => add.mutate(v)} error={add.error} pending={add.isPending} />
      </Section>
    </>
  );
}
