import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { Card, Field, Form, Me, useAction, useApp, useLoad, useT } from "../ui";

type Course = { id: string; kind: string; name_cs: string; name_en: string };

/** The application: a visitor (with contact details) or a signed-in parent. */
export function Apply({ signedIn = false }: { signedIn?: boolean }) {
  const tr = useT();
  const { lang } = useApp();
  const act = useAction();
  const { data: courses } = useLoad<Course[]>("school/public/courses");
  const [done, setDone] = useState(false);
  if (done) return <Card><p>{tr("received")}</p></Card>;
  const contact: Field[] = [
    { name: "parent_name", label: tr("parentName") },
    { name: "email", label: tr("email"), type: "email" },
    { name: "phone", label: tr("phone") },
  ];
  const fields: Field[] = [
    ...(signedIn ? [] : contact),
    { name: "child_name", label: tr("childName") },
    { name: "birth_date", label: tr("birthDate"), type: "date" },
    { name: "course_id", label: tr("course"), type: "select", options: courses?.map((c) => [c.id, lang === "cs" ? c.name_cs : c.name_en]) },
    { name: "duration", label: tr("length"), type: "select", options: [[30, "30"], [45, "45"], [60, "60"]], optional: true },
    { name: "preferred", label: tr("preferred"), type: "textarea", optional: true },
    { name: "experience", label: tr("experience"), type: "textarea", optional: true },
  ];
  return (
    <Card title={tr("apply")}>
      <Form
        fields={fields}
        submit={tr("send")}
        onSubmit={async (v) => {
          const body = { ...v, duration: v.duration || null };
          const ok = await act(() =>
            api(signedIn ? "school/me/applications" : "school/public/applications", "POST", signedIn ? body : { ...body, language: lang }),
          );
          if (ok) setDone(true);
        }}
      />
    </Card>
  );
}

export function SignIn() {
  const tr = useT();
  const act = useAction();
  const { setMe } = useApp();
  const go = useNavigate();
  return (
    <>
      <Card title={tr("parentSignIn")}>
        <Form fields={[{ name: "email", label: tr("email"), type: "email" }]} submit={tr("sendLink")} reset
          onSubmit={(v) => act(() => api("identity/link", "POST", v), tr("linkSent"))} />
      </Card>
      <Card title={tr("staffSignIn")}>
        <Form fields={[{ name: "email", label: tr("email"), type: "email" }, { name: "password", label: tr("password"), type: "password" }]}
          submit={tr("signIn")}
          onSubmit={(v) => act(async () => { setMe(await api<Me>("identity/login", "POST", v)); go("/"); }, "")} />
      </Card>
    </>
  );
}

/** A button, not an automatic sign-in: mail scanners that open links must not use it up. */
export function SignInLink() {
  const tr = useT();
  const { token } = useParams();
  const { setMe } = useApp();
  const act = useAction();
  const go = useNavigate();
  return (
    <Card title="Songthrush">
      <button onClick={() => act(async () => { setMe(await api<Me>("identity/link/consume", "POST", { token })); go("/"); }, "")}>
        {tr("signIn")}
      </button>
    </Card>
  );
}
