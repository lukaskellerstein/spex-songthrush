import { ReactNode, StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useNavigate, useParams } from "react-router-dom";
import { api } from "./api";
import { Lang, t } from "./i18n";
import { Apply, SignIn, SignInLink } from "./pages/public";
import * as parent from "./pages/parent";
import { Summer, SummerCard, SummerOffice } from "./pages/summer";
import { FreeTimes, TeacherAvailability, TeacherLessons, TeacherStudents } from "./pages/teacher";
import { Accounts, Applications, Families, MyPassword } from "./pages/office/people";
import { Concerts, Lessons, Setup, Timetable } from "./pages/office/timetable";
import { Instruments, Invoices, Payments, Payroll } from "./pages/office/money";
import { Messages, Numbers, Prices } from "./pages/office/other";
import { App, Me, useAction } from "./ui";
import "./style.css";

type Page = [path: string, label: string, element: ReactNode];

function pages(me: Me, lang: Lang): Page[] {
  if (me.role === "parent")
    return [
      ["/", t(lang, "home"), <parent.Home />],
      ["/makeups", t(lang, "makeups"), <parent.Makeups />],
      ["/invoices", t(lang, "invoices"), <parent.Invoices />],
      ["/add", t(lang, "addChild"), <Apply signedIn />],
      ["/summer", t(lang, "summer"), <Summer signedIn />],
      ["/settings", t(lang, "settings"), <parent.Settings />],
    ];
  if (me.role === "teacher")
    return [
      ["/", "Lekce", <TeacherLessons />],
      ["/students", "Studenti", <TeacherStudents />],
      ["/availability", "Kdy mohu učit", <TeacherAvailability />],
      ["/freetimes", "Náhradní termíny", <FreeTimes />],
      ["/password", "Heslo", <MyPassword />],
    ];
  const office: Page[] = [
    ["/applications", "Přihlášky", <Applications />],
    ["/families", "Rodiny", <Families />],
    ["/timetable", "Rozvrh", <Timetable />],
    ["/lessons", "Lekce", <Lessons />],
    ["/invoices", "Faktury", <Invoices />],
    ["/payments", "Platby", <Payments />],
    ["/instruments", "Nástroje", <Instruments />],
    ["/payroll", "Uzávěrka", <Payroll />],
    ["/messages", "Zprávy", <Messages />],
    ["/concerts", "Koncerty", <Concerts />],
    ["/summer", "Letní kurz", <SummerOffice />],
    ["/accounts", "Účty", <Accounts />],
    ["/setup", "Nastavení školy", <Setup />],
    ["/prices", me.role === "director" ? "Ceny a sazby" : "Ceník", <Prices />],
    ["/password", "Heslo", <MyPassword />],
  ];
  const numbers: Page = ["/numbers", "Čísla školy", <Numbers />];
  const first = me.role === "director" ? [numbers, ...office] : [...office, numbers];
  return [["/", first[0][1], first[0][2]], ...first.slice(1)];
}

/** The fake card page: for a summer course anyone, for an invoice the signed-in parent. */
function Pay({ me }: { me: Me | null }) {
  const { session } = useParams();
  if (session?.startsWith("summer-")) return <SummerCard />;
  return me?.role === "parent" ? <parent.FakeCard /> : <Navigate to="/" replace />;
}

function Shell({ me, lang, setLang, setMe }: { me: Me | null; lang: Lang; setLang: (l: Lang) => void; setMe: (m: Me | null) => void }) {
  const act = useAction();
  const go = useNavigate();
  const staff = me && me.role !== "parent";
  const list: Page[] = me ? pages(me, lang) : [["/", t(lang, "signIn"), <SignIn />], ["/apply", t(lang, "apply"), <Apply />], ["/summer", t(lang, "summer"), <Summer />]];
  const signOut = () => act(async () => { await api("identity/logout", "POST"); setMe(null); go("/"); }, "");
  return (
    <>
      <header className="noprint">
        <strong>Songthrush</strong>
        <nav>{list.map(([path, label]) => <NavLink key={path} to={path} end>{label}</NavLink>)}</nav>
        <span className="right">
          {!staff && <button className="secondary" onClick={() => setLang(lang === "cs" ? "en" : "cs")}>{lang === "cs" ? "English" : "Česky"}</button>}
          {me && <>{me.name} <button className="secondary" onClick={signOut}>{t(lang, "signOut")}</button></>}
        </span>
      </header>
      <main>
        <Routes>
          {list.map(([path, , element]) => <Route key={path} path={path} element={element} />)}
          <Route path="/signin/:token" element={<SignInLink />} />
          <Route path="/pay/fake/:session" element={<Pay me={me} />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </>
  );
}

function Root() {
  const [me, setMeState] = useState<Me | null | undefined>(undefined);
  const [lang, setLangState] = useState<Lang>(() => (localStorage.getItem("lang") === "en" ? "en" : "cs"));
  const [note, setNote] = useState<{ text: string; bad: boolean } | null>(null);
  const setLang = (l: Lang) => { localStorage.setItem("lang", l); setLangState(l); };
  // Staff work in Czech; a parent starts in the family's language.
  const setMe = (m: Me | null) => {
    if (m && m.role !== "parent") setLangState("cs");
    else if (m && !localStorage.getItem("lang")) setLangState(m.language);
    setMeState(m);
  };
  const say = useCallback((text: string, bad = false) => {
    if (!text) return;
    setNote({ text, bad });
    window.setTimeout(() => setNote(null), bad ? 8000 : 2500);
  }, []);
  useEffect(() => { api<Me>("identity/me").then(setMe, () => setMe(null)); }, []);
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);
  if (me === undefined) return null;
  return (
    <App.Provider value={{ lang, setLang, me, setMe, say }}>
      <BrowserRouter>
        <Shell me={me} lang={lang} setLang={setLang} setMe={setMe} />
      </BrowserRouter>
      {note && <div role="status" className={`toast ${note.bad ? "bad" : ""}`} onClick={() => setNote(null)}>{note.text}</div>}
    </App.Provider>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><Root /></StrictMode>);
