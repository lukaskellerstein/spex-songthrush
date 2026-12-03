/** Where a rental's deposit is, in words; the office and the family see the same. */
import type { FamilyRental } from "../../api/billing";
import { formatDate } from "../../components/format";
import { useI18n } from "../../i18n";

export function DepositLine({ rental }: { rental: FamilyRental }) {
  const { t, language } = useI18n();
  const date = rental.deposit_repaid_on ? formatDate(rental.deposit_repaid_on, language) : "";
  return <p>{t(`deposit.${rental.deposit}`, { date })}</p>;
}
