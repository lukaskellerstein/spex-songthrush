/** After a restore nobody is reminded or newly blocked until the books are up to date. */
import { billing, type Hold } from "../../api/billing";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatMomentDate } from "../../components/format";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";

export function HoldBanner({ hold, onCleared }: { hold: Hold | null; onCleared: () => Promise<unknown> }) {
  const { t, language } = useI18n();
  const submit = useSubmit();
  if (!hold?.since) return null;
  const date = formatMomentDate(hold.since, language);
  return (
    <section className="card error" aria-label={t("hold.title")}>
      <p>
        <strong>{t("hold.title")}</strong>
      </p>
      <p>{t("hold.text", { date })}</p>
      <button
        type="button"
        disabled={submit.busy}
        onClick={() => {
          if (!window.confirm(t("hold.confirm"))) return;
          submit.run(async () => {
            await billing.clearHold();
            await onCleared();
          });
        }}
      >
        {t("hold.clear")}
      </button>
      <ErrorMessage error={submit.error} />
    </section>
  );
}
