import { useTranslation } from "react-i18next";
import { useGet } from "../../../api/hooks";
import { ErrorText, Section, Table } from "../../../components/ui";

type Course = {
  id: string; name_cs: string; first_day: string; last_day: string; start: string; end: string; state: string;
  children: { id: string; name: string; contacts: { email: string; phone: string }[] }[];
};

export function SummerTeaching() {
  const { t } = useTranslation();
  const courses = useGet<Course[]>("school", "/my/summer-teaching");
  return (
    <>
      {courses.data?.length === 0 && <p className="muted">{t("common.nothing")}</p>}
      {courses.data?.map((c) => (
        <Section key={c.id} title={c.name_cs}>
          <p>{c.first_day} – {c.last_day}, {c.start}–{c.end}. {t(`summerStates.${c.state}`)}</p>
          <Table rows={c.children} columns={[
            [t("common.name"), (x) => x.name],
            [t("summer.parents"), (x) => x.contacts.map((p) => <div key={p.email}>{p.phone} {p.email}</div>)],
          ]} />
        </Section>
      ))}
      <ErrorText error={courses.error} />
    </>
  );
}
