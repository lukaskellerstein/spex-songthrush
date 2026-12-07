import { useTranslation } from "react-i18next";
import { useGet } from "../api/hooks";
import type { Invoice } from "../features/office/billing/types";
import { ErrorText } from "./ui";

/** For a parent: why no place can be given, and what to pay. Nothing when nothing is overdue. */
export function HeldBack() {
  const { t, i18n } = useTranslation();
  const unpaid = useGet<Invoice[]>("billing", "/unpaid");
  const lang = i18n.language === "en" ? "en" : "cs";
  if (unpaid.error) return <ErrorText error={unpaid.error} />;
  if (!unpaid.data?.length) return null;
  return (
    <div className="error" role="alert">
      <p>{t("errors.family_held_back")}</p>
      <ul>
        {unpaid.data.map((i) => (
          <li key={i.id}>
            {t("billing.number")}: <a href={`/api/billing/invoices/${i.id}/document?lang=${lang}`} target="_blank" rel="noreferrer">{i.number}</a>
            {` · ${t("billing.owed")}: ${i.owed} Kč · ${t("billing.due")}: ${i.due_on} · ${t("billing.symbol")}: ${i.variable_symbol}`}
          </li>
        ))}
      </ul>
    </div>
  );
}
