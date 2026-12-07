// The summer course: dates, price, who is booked and the accountant's file.
import { useState } from "react";
import { api } from "../api";
import { Act, Form, Table, useData } from "../ui";
import { day } from "./common";

interface Course {
  id: string; start: string; end: string; price: number | null; status: string;
  room: string; booked: number; places: number;
}
interface Booking {
  id: string; child: string; age: number; parent_name: string; email: string; phone: string;
  amount: number; status: string;
}

const COURSE_STATE: Record<string, string> = { open: "platí", cancelled: "zrušen" };
const BOOKING_STATE: Record<string, string> = { paid: "zaplaceno", cancelled: "zrušeno, peníze se vracejí" };

export function Summer({ director }: { director: boolean }) {
  const [courses, reload] = useData<Course[]>("school/summer/courses");
  const [chosen, setChosen] = useState("");
  const [bookings, reloadBookings] = useData<Booking[]>(chosen ? `school/summer/courses/${chosen}/bookings` : null);
  const course = courses?.find((c) => c.id === chosen);
  return (
    <section>
      <h1>Letní kurz</h1>
      <Table
        head={["Týden", "Místnost", "Cena", "Přihlášeno", "Stav", ""]}
        rows={courses?.map((c) => [
          `${day(c.start)} – ${day(c.end)}`, c.room, c.price ? `${c.price} Kč` : "nenastavena",
          `${c.booked} / ${c.places}`, COURSE_STATE[c.status],
          <button type="button" onClick={() => setChosen(c.id)}>Otevřít</button>,
        ])}
      />
      <p><a href="/api/billing/summer/payments.csv">Stáhnout platby a vratky pro účetní (CSV)</a></p>
      <h2>Nový kurz</h2>
      <p>Pět dopolední od 9:00 do 12:00 v sále, pondělí až pátek v červenci. Když týden před začátkem není
        aspoň 6 dětí, kurz se sám zruší a peníze se vrátí na karty.</p>
      <Form
        submit="Založit kurz"
        done={reload}
        fields={[{ name: "start", label: "První den (pondělí)", type: "date" }]}
        onSubmit={(values) => api("POST", "school/summer/courses", values)}
      />
      {course && (
        <>
          <h2>Kurz od {day(course.start)}</h2>
          {director && (
            <Form
              key={course.id}
              reset={false}
              submit="Uložit cenu"
              done={reload}
              fields={[{ name: "price", label: "Cena za dítě (Kč)", type: "number", value: course.price }]}
              onSubmit={(values) => api("PUT", `school/summer/courses/${course.id}/price`, values)}
            />
          )}
          <Table
            head={["Dítě", "Věk", "Rodič", "E-mail", "Telefon", "Částka", "Platba", ""]}
            rows={bookings?.map((b) => [
              b.child, b.age, b.parent_name, b.email, b.phone, `${b.amount} Kč`, BOOKING_STATE[b.status],
              b.status === "paid" && (
                <Act label="Zrušit a vrátit peníze" done={() => { reload(); reloadBookings(); }}
                  run={() => api("POST", `school/summer/bookings/${b.id}/cancel`)} />
              ),
            ])}
          />
        </>
      )}
    </section>
  );
}
