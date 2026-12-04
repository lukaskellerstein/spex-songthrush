// One file with everything every service keeps about the family.
import { api } from "../api";
import { useLanguage } from "../i18n";
import { Act } from "../ui";

const SERVICES = ["identity", "school", "billing", "messages"];

// A service that has nothing about the family answers 404; any other failure stops the download.
async function collect(): Promise<Record<string, unknown>> {
  const parts = await Promise.all(
    SERVICES.map((name) =>
      api("GET", `${name}/my/data`).then(
        (data) => [name, data] as const,
        (error) => {
          if (error.status === 404) return [name, null] as const;
          throw error;
        },
      ),
    ),
  );
  return Object.fromEntries(parts);
}

export function MyData() {
  const { t } = useLanguage();
  async function download() {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(await collect(), null, 2)], { type: "application/json" }));
    link.download = "songthrush-data.json";
    link.click();
    URL.revokeObjectURL(link.href);
  }
  return (
    <section>
      <h1>{t("parent.data.title")}</h1>
      <p>{t("parent.data.text")}</p>
      <Act label={t("parent.data.download")} run={download} />
    </section>
  );
}
