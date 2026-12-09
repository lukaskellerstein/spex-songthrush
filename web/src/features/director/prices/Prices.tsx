import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { Form, Section, Table, type Field, type Values } from "../../../components/ui";
import type { Me } from "../../../app/App";

type Catalog = {
  teachers: { id: string; name: string }[];
  courses: { id: string; name_cs: string; minutes: number }[];
  terms: { school_year_id: string; year_label: string; number: number }[];
};
type Price = { id: string; school_year_id: string; course_id: string; amount: number };
type Rate = { id: string; teacher_id: string; kind: string; per_hour: number; valid_from: string };
type Discount = { id: string; school_year_id: string; term_number: number; percent: number; covers_rent: boolean; locked: boolean };
type Details = { name: string; address: string; company_id: string; bank_account: string } | null;

export function Prices({ me }: { me: Me }) {
  const { t } = useTranslation();
  const catalog = useGet<Catalog>("billing", "/catalog");
  const prices = useGet<Price[]>("billing", "/prices");
  const discounts = useGet<Discount[]>("billing", "/family-discounts");
  const rates = useGet<Rate[]>("billing", "/pay-rates");
  const details = useGet<Details>("billing", "/school-details");
  const [round, setRound] = useState(0);
  const done = () => setRound((n) => n + 1);
  const years = new Map(catalog.data?.terms.map((x) => [x.school_year_id, x.year_label]));
  const course = (id: string) => catalog.data?.courses.find((c) => c.id === id)?.name_cs ?? "";
  const teacher = (id: string) => catalog.data?.teachers.find((c) => c.id === id)?.name ?? "";
  const price = useSend((v: Values) => api("billing", "/prices", { method: "PUT", body: { ...v, amount: Number(v.amount) } }), done);
  const discount = useSend((v: Values) => api("billing", "/family-discounts", { method: "PUT", body: { school_year_id: v.school_year_id, term_number: Number(v.term_number), percent: Number(v.percent), covers_rent: Boolean(v.covers_rent) } }), done);
  const rate = useSend((v: Values) => api("billing", "/pay-rates", { body: { ...v, per_hour: Number(v.per_hour) } }), done);
  const save = useSend((v: Values) => api("billing", "/school-details", { method: "PUT", body: v }));
  const director = me.role === "director";
  const priceFields: Field[] = [
    { name: "school_year_id", label: t("setup.year"), type: "select", options: [...years] },
    { name: "course_id", label: t("setup.course"), type: "select", options: catalog.data?.courses.map((c) => [c.id, c.name_cs]) },
    { name: "amount", label: t("prices.amount"), type: "number" },
  ];
  return (
    <>
      <Section title={t("prices.prices")}>
        <Table rows={prices.data} columns={[
          [t("setup.year"), (p) => years.get(p.school_year_id)],
          [t("setup.course"), (p) => course(p.course_id)],
          [t("prices.amount"), (p) => `${p.amount} Kč`],
        ]} />
        {director && <Form key={round} fields={priceFields} submit={t("common.save")} onSubmit={(v) => price.mutate(v)} error={price.error} />}
      </Section>
      <Section title={t("discounts.title")}>
        <p className="muted">{t("discounts.intro")}</p>
        <Table rows={discounts.data} columns={[
          [t("setup.year"), (d) => years.get(d.school_year_id)],
          [t("discounts.term"), (d) => d.term_number],
          [t("discounts.percent"), (d) => `${d.percent} %`],
          [t("discounts.coversRent"), (d) => t(d.covers_rent ? "discounts.yes" : "discounts.no")],
          ["", (d) => t(d.locked ? "discounts.locked" : "discounts.open")],
        ]} />
        {director && <Form key={round} fields={[
          { name: "school_year_id", label: t("setup.year"), type: "select", options: [...years] },
          { name: "term_number", label: t("discounts.term"), type: "select", options: [["1", "1"], ["2", "2"]] },
          { name: "percent", label: t("discounts.percent"), type: "number" },
          { name: "covers_rent", label: t("discounts.coversRent"), type: "checkbox" },
        ]} submit={t("common.save")} onSubmit={(v) => discount.mutate(v)} error={discount.error} />}
      </Section>
      <Section title={t("prices.rates")}>
        <Table rows={rates.data} columns={[
          [t("accounts.teacher"), (r) => teacher(r.teacher_id)],
          [t("setup.kind"), (r) => t(`setup.${r.kind}`)],
          [t("prices.perHour"), (r) => `${r.per_hour} Kč`],
          [t("prices.validFrom"), (r) => r.valid_from],
        ]} />
        {director && <Form key={round} fields={[
          { name: "teacher_id", label: t("accounts.teacher"), type: "select", options: catalog.data?.teachers.map((x) => [x.id, x.name]) },
          { name: "kind", label: t("setup.kind"), type: "select", options: [["individual", t("setup.individual")], ["group", t("setup.group")]] },
          { name: "per_hour", label: t("prices.perHour"), type: "number" },
          { name: "valid_from", label: t("prices.validFrom"), type: "date" },
        ]} submit={t("common.save")} onSubmit={(v) => rate.mutate(v)} error={rate.error} />}
      </Section>
      {director && details.isSuccess && (
        <Section title={t("prices.details")}>
          <Form fields={[
            { name: "name", label: t("common.name"), value: details.data?.name },
            { name: "address", label: t("prices.address"), value: details.data?.address },
            { name: "company_id", label: t("prices.companyId"), value: details.data?.company_id },
            { name: "bank_account", label: t("prices.bankAccount"), value: details.data?.bank_account },
          ]} submit={t("common.save")} onSubmit={(v) => save.mutate(v)} error={save.error} />
        </Section>
      )}
    </>
  );
}
