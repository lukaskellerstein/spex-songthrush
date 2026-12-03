import { useTranslation } from "react-i18next";
import { api } from "../../../api/client";
import { useGet, useSend } from "../../../api/hooks";
import { ErrorText, Section, Table } from "../../../components/ui";
import type { Invoice } from "../../office/billing/types";

export function Invoices() {
  const { t, i18n } = useTranslation();
  const invoices = useGet<Invoice[]>("billing", "/invoices");
  const lang = i18n.language === "en" ? "en" : "cs";
  const pay = useSend((id: string) => api<{ redirect_url: string }>("billing", `/invoices/${id}/card-payments`, { method: "POST" }), (r) => window.location.assign(r.redirect_url));
  return (
    <Section title={t("nav.invoices")}>
      <p className="muted">{t("billing.howToPay")}</p>
      <Table rows={invoices.data} columns={[
        [t("billing.number"), (i) => <a href={`/api/billing/invoices/${i.id}/document?lang=${lang}`} target="_blank" rel="noreferrer">{i.number}</a>],
        [t("billing.charged"), (i) => `${i.total} Kč`],
        [t("billing.due"), (i) => i.due_on],
        [t("billing.symbol"), (i) => i.variable_symbol],
        [t("timetable.state"), (i) => t(`invoiceStates.${i.state}`)],
        ["", (i) => i.state === "issued" && <button type="button" disabled={pay.isPending} onClick={() => pay.mutate(i.id)}>{t("billing.payByCard")}</button>],
      ]} />
      <ErrorText error={pay.error ?? invoices.error} />
    </Section>
  );
}
