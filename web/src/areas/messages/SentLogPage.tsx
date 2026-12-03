/** What went to whom and when. */
import { useCallback, useState } from "react";

import { messages, type Logged } from "../../api/messages";
import { ErrorMessage } from "../../components/ErrorMessage";
import { formatMoment } from "../../components/format";
import { useLoad } from "../../components/useLoad";
import { useSubmit } from "../../components/useSubmit";
import { useI18n } from "../../i18n";
import { TextField } from "../joining/fields";

type Page = { items: Logged[]; more: boolean };

export function SentLogPage() {
  const { t } = useI18n();
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const load = useCallback(() => messages.log(search, 0), [search]);
  const first = useLoad(load);
  // Older pages belong to the first page they were loaded after.
  const [older, setOlder] = useState<(Page & { after: Page }) | null>(null);
  const more = useSubmit();
  const extra = older && older.after === first.data ? older : null;
  // A later page may hold messages that arrived since the first: newest first all the same.
  const shown = first.data
    ? [...first.data.items, ...(extra?.items ?? [])].sort((a, b) => Date.parse(b.queued_at) - Date.parse(a.queued_at))
    : [];

  const loadOlder = () =>
    more.run(async () => {
      const after = first.data!;
      const next = await messages.log(search, shown.length);
      // New messages push older ones down: none is listed twice.
      const known = new Set(shown.map((item) => item.id));
      const added = next.items.filter((item) => !known.has(item.id));
      setOlder({ after, items: [...(extra?.items ?? []), ...added], more: next.more });
    });

  return (
    <>
      <h1>{t("sent.title")}</h1>
      <form
        aria-label={t("sent.search")}
        onSubmit={(event) => {
          event.preventDefault();
          more.touched();
          if (typed === search) first.reload();
          else setSearch(typed);
        }}
      >
        <TextField label={t("sent.query")} type="search" required={false} value={typed} onChange={setTyped} />
        <button>{t("sent.search")}</button>
      </form>
      <ErrorMessage error={first.error} />
      {first.data === null && !first.error && <p>{t("app.loading")}</p>}
      {first.data?.items.length === 0 && <p className="muted">{t("sent.empty")}</p>}
      {shown.map((item) => (
        <Message key={item.id} item={item} />
      ))}
      {(extra ?? first.data)?.more && (
        <button type="button" className="secondary" disabled={more.busy} onClick={loadOlder}>
          {t("sent.older")}
        </button>
      )}
      <ErrorMessage error={more.error} />
    </>
  );
}

function Message({ item }: { item: Logged }) {
  const { t, language } = useI18n();
  const title = `${item.name}, ${t(`message.kind.${item.kind}`)}`;
  return (
    <section className="card" aria-label={title}>
      <h3>{title}</h3>
      <p>
        {t(`message.channel.${item.channel}`)}: {item.address}
      </p>
      <p className="muted">
        {t("sent.queuedAt", { time: formatMoment(item.queued_at, language) })} ·{" "}
        {item.sent_at
          ? t("sent.sentAt", { time: formatMoment(item.sent_at, language) })
          : t(item.status === "expired" ? "sent.expired" : "sent.waiting")}
      </p>
      <details>
        <summary>{item.subject || t("sent.text")}</summary>
        {item.body === null ? (
          <p className="muted">{t("sent.hidden")}</p>
        ) : (
          <p className="message-body">{item.body}</p>
        )}
      </details>
    </section>
  );
}
