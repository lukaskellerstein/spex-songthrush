import { joining } from "../../api/joining";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useLoad } from "../../components/useLoad";
import { useI18n } from "../../i18n";
import { ApplicationCard, loadSetup, useGroupLabel } from "./ApplicationCard";
import { useCourseName } from "./fields";

/** Per instrument or group: who waits, first come first served, and the free places. */
export function WaitingPage() {
  const { t } = useI18n();
  const courseName = useCourseName();
  const label = useGroupLabel();
  const lists = useLoad(joining.waitingLists);
  const setup = useLoad(loadSetup);
  const error = lists.error ?? setup.error;
  const reload = () => Promise.all([lists.reload(), setup.reload()]);
  return (
    <>
      <h1>{t("waiting.title")}</h1>
      <ErrorMessage error={error} />
      {lists.data === null && !error && <p>{t("app.loading")}</p>}
      {lists.data?.length === 0 && <p className="muted">{t("waiting.empty")}</p>}
      {lists.data?.map((list) => {
        const name = courseName(list.course, list.instrument);
        return (
          <section key={list.course?.id ?? list.instrument} aria-label={name}>
            <h2>{name}</h2>
            {list.groups.length > 0 && (
              <ul className="rows">
                {list.groups.map((group) => (
                  <li key={group.id}>{label(group)}</li>
                ))}
              </ul>
            )}
            {list.entries.length === 0 && <p className="muted">{t("waiting.nobody")}</p>}
            <ol className="queue">
              {list.entries.map((entry) => (
                <li key={entry.id}>
                  <ApplicationCard application={entry} first={entry.first} setup={setup.data} onChanged={reload} />
                </li>
              ))}
            </ol>
          </section>
        );
      })}
    </>
  );
}
