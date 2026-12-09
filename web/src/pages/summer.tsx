import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../api";
import { date, money } from "../i18n";
import { Card, Field, Form, Loading, Table, useAction, useApp, useLoad, useT } from "../ui";

type Course = { id: string; first_day: string; last_day: string; price: number; status: string; open: boolean; free: number };

/** Billing hears of a new booking a moment after the school does. */
async function checkout(bookingId: string): Promise<string> {
  for (let attempt = 0; ; attempt++) {
    try {
      return (await api<{ url: string }>(`billing/public/summer/${bookingId}/card`, "POST")).url;
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 404) || attempt >= 20) throw e;
      await new Promise((done) => setTimeout(done, 500));
    }
  }
}

/** The summer course: a visitor or a signed-in parent books a child and goes on to pay. */
export function Summer({ signedIn = false }: { signedIn?: boolean }) {
  const tr = useT();
  const { lang } = useApp();
  const act = useAction();
  const go = useNavigate();
  const { data } = useLoad<Course[]>("school/public/summer");
  if (!data) return <Loading />;
  if (!data.length) return <Card title={tr("summer")}><p>{tr("noSummer")}</p></Card>;
  const contact: Field[] = [
    { name: "parent_name", label: tr("parentName") },
    { name: "email", label: tr("email"), type: "email" },
    { name: "phone", label: tr("phone") },
  ];
  const child: Field[] = [
    { name: "child_name", label: tr("childName") },
    { name: "birth_date", label: tr("birthDate"), type: "date" },
  ];
  return (
    <>
      {data.map((c) => (
        <Card key={c.id} title={`${tr("summer")}: ${date(c.first_day, lang)} – ${date(c.last_day, lang)}`}>
          <p>{tr("summerAbout")}</p>
          <p><b>{money(c.price)}</b></p>
          {c.status === "cancelled" ? <p>{tr("summerCancelled")}</p>
            : !c.open ? <p>{tr("summerClosed")}</p>
            : c.free === 0 ? <p>{tr("summerNoPlaces")}</p>
            : (
              <>
                <p>{tr("summerFree")}: {c.free}</p>
                <Form
                  fields={[...(signedIn ? [] : contact), ...child]}
                  submit={tr("bookAndPay")}
                  onSubmit={(v) => act(async () => {
                    const path = signedIn ? `school/me/summer/${c.id}/bookings` : `school/public/summer/${c.id}/bookings`;
                    const { booking_id } = await api(path, "POST", signedIn ? v : { ...v, language: lang });
                    go(await checkout(booking_id));
                  }, "")}
                />
              </>
            )}
        </Card>
      ))}
    </>
  );
}

/** The fake provider's page for a summer course payment. */
export function SummerCard() {
  const tr = useT();
  const act = useAction();
  const { session } = useParams();
  const { data, reload } = useLoad<{ amount: number; status: string }>(`billing/public/fake-card/${session}`);
  const [busy, setBusy] = useState(false);
  if (!data) return <Loading />;
  const finish = async (outcome: string) => {
    setBusy(true);
    await act(() => api(`billing/public/fake-card/${session}`, "POST", { outcome }), "");
    setBusy(false);
    reload();
  };
  return (
    <Card title={tr("fakeCard")}>
      <p>{tr("summer")}: <b>{money(data.amount)}</b></p>
      {data.status !== "open" && <p>{tr(`card.${data.status}`)}</p>}
      {(data.status === "open" || data.status === "declined") && (
        <div className="row">
          <button disabled={busy} onClick={() => finish("paid")}>{tr("payNow")}</button>
          <button disabled={busy} className="secondary" onClick={() => finish("declined")}>{tr("declineCard")}</button>
        </div>
      )}
    </Card>
  );
}

const STATUS: Record<string, string> = { open: "čeká na přihlášky", going: "koná se", cancelled: "zrušen" };
const BOOKING: Record<string, string> = { paying: "právě platí", booked: "zaplaceno", returned: "peníze vráceny" };

/** Office and director. Only the director sets up a course, because it sets a price. */
export function SummerOffice() {
  const act = useAction();
  const { me } = useApp();
  const setup = useLoad<any>("school/setup");
  const courses = useLoad<any[]>("school/summer");
  if (!setup.data || !courses.data) return <Loading />;
  return (
    <>
      {me?.role === "director" && (
        <Card title="Nový letní kurz">
          <p>Pět dní po sobě, 9:00–12:00 v sále, 6 až 12 dětí od 7 do 12 let. Když týden před začátkem není zaplaceno aspoň 6 míst, kurz se sám zruší a peníze se vrátí na karty.</p>
          <Form reset submit="Vypsat kurz" fields={[
            { name: "first_day", label: "První den", type: "date" },
            { name: "room_id", label: "Sál", type: "select", options: setup.data.rooms.filter((r: any) => r.is_hall).map((r: any) => [r.id, r.name]) },
            { name: "price", label: "Cena za dítě (Kč)", type: "number" },
          ]} onSubmit={(v) => act(async () => { await api("school/summer", "POST", v); courses.reload(); })} />
        </Card>
      )}
      {!courses.data.length && <Card title="Letní kurz"><p className="muted">Zatím není vypsán žádný kurz.</p></Card>}
      {courses.data.map((c) => (
        <Card key={c.id} title={`Letní kurz ${date(c.first_day)} – ${date(c.last_day)}, ${c.room_name}`}>
          <p>{STATUS[c.status]} · zaplaceno {c.booked} z 12 · {money(c.price)}</p>
          <Table head={["Dítě", "Narození", "Rodič", "Telefon", "E-mail", "Stav"]} rows={c.bookings.map((b: any) =>
            [b.student_name, date(b.birth_date), b.family_name, b.phone, b.email, BOOKING[b.status]])} />
        </Card>
      ))}
    </>
  );
}
