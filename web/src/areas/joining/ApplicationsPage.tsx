import { useState } from "react";

import { joining, STATUSES, type Status } from "../../api/joining";
import { ErrorMessage } from "../../components/ErrorMessage";
import { useLoad } from "../../components/useLoad";
import { useI18n } from "../../i18n";
import { ApplicationCard, loadSetup } from "./ApplicationCard";

const OPEN: Status[] = ["new", "waiting", "offered"];

export function ApplicationsPage() {
  const { t } = useI18n();
  const applications = useLoad(joining.applications);
  const setup = useLoad(loadSetup);
  const [filter, setFilter] = useState<Status | "open" | "all">("open");
  const error = applications.error ?? setup.error;
  const shown = applications.data?.filter(
    (a) => filter === "all" || (filter === "open" ? OPEN.includes(a.status) : a.status === filter),
  );
  const reload = () => Promise.all([applications.reload(), setup.reload()]);
  return (
    <>
      <h1>{t("applications.title")}</h1>
      <ErrorMessage error={error} />
      {applications.data === null && !error && <p>{t("app.loading")}</p>}
      <label className="narrow">
        {t("applications.filter")}
        <select value={filter} onChange={(e) => setFilter(e.target.value as typeof filter)}>
          <option value="open">{t("applications.open")}</option>
          {STATUSES.map((status) => (
            <option key={status} value={status}>
              {t(`status.${status}`)}
            </option>
          ))}
          <option value="all">{t("applications.all")}</option>
        </select>
      </label>
      {shown?.length === 0 && <p className="muted">{t("applications.empty")}</p>}
      {shown?.map((application) => (
        <ApplicationCard key={application.id} application={application} setup={setup.data} onChanged={reload} />
      ))}
    </>
  );
}
