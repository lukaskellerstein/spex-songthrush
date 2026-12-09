import { Link } from 'react-router-dom'
import { DateField } from '../../components/fields'
import { ActionButton, Badge, Card, Expand, Field, Form, Load, Page, Table } from '../../components/ui'
import { api } from '../../lib/api'
import { useAuth } from '../../lib/auth'
import { addDays, fmtDate, money, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { SummerBooking, SummerCourse } from '../../lib/types'

type Row = SummerCourse & { booked: number; bookings: (SummerBooking & { parent: string; email: string })[] }

const STATUS: Record<string, string> = { booked: 'zaplaceno', refund_due: 'ČEKÁ NA VRÁCENÍ', refunded: 'vráceno na kartu' }

export function SummerCourses() {
  const director = useAuth().me?.role === 'director'
  const courses = useGet<Row[]>('billing/office/summer-courses')
  // A new course reaches the money part of the system a moment later.
  const reloadSoon = () => window.setTimeout(courses.reload, 1500)

  return (
    <Page
      title="Letní kurz"
      intro="Pět dopolední po sobě, 9:00–12:00 v sále, pro děti 7–12 let, nejvýše 12 dětí. Rodiče platí hned kartou. Je-li týden před začátkem méně než 6 dětí, kurz se sám zruší a peníze se vrátí."
    >
      <Expand label="Nový letní kurz" kind="primary">
        {() => (
          <Form
            submit="Vytvořit a obsadit sál"
            reset
            onSubmit={async (v) => {
              await api.post('school/office/summer-courses', { start: v.text('start') })
              reloadSoon()
              return 'Vytvořeno. Přihlašovat lze, až ředitel nastaví cenu.'
            }}
          >
            <DateField name="start" label="První den (z pěti po sobě)" min={addDays(today(), 8)} />
          </Form>
        )}
      </Expand>
      <Load of={courses}>
        {(list) => (
          <>
            {!list.length && <p className="muted">Zatím žádný letní kurz.</p>}
            {list.map((c) => (
              <Card
                key={c.id}
                title={
                  <>
                    {fmtDate(c.first_day, 'cs')} – {fmtDate(c.last_day, 'cs')}{' '}
                    {c.cancelled ? (
                      <Badge kind="bad">{c.cancel_reason === 'too_few' ? 'zrušeno: málo dětí' : 'zrušeno'}</Badge>
                    ) : c.confirmed ? (
                      <Badge kind="ok">koná se</Badge>
                    ) : (
                      <Badge kind="warn">rozhodne se {fmtDate(c.decided_on, 'cs')}</Badge>
                    )}
                  </>
                }
              >
                <p>
                  Zaplaceno míst: {c.booked} z {c.places} · cena:{' '}
                  {c.price === null ? <strong>nenastavena – nelze přihlašovat</strong> : money(c.price, 'cs')}
                </p>
                {director && !c.cancelled && c.first_day > today() && (
                  <Expand label="Nastavit cenu">
                    {(close) => (
                      <Form
                        submit="Uložit cenu"
                        onSubmit={async (v) => {
                          await api.put(`billing/director/summer-courses/${c.id}/price`, { price: v.number('price') })
                          close()
                          courses.reload()
                        }}
                      >
                        <Field label="Cena za dítě v Kč" hint="Kdo už zaplatil, tomu se nic nemění.">
                          <input name="price" type="number" required min={1} max={1000000} defaultValue={c.price ?? ''} />
                        </Field>
                      </Form>
                    )}
                  </Expand>
                )}
                <Table head={['Dítě', 'Rodič', 'Částka', 'Stav']} empty="Zatím nikdo.">
                  {c.bookings.map((b) => (
                    <tr key={b.id}>
                      <td>{b.child || '—'}</td>
                      <td>
                        {b.parent ? <Link to={`/office/families/${b.family_id}`}>{b.parent}</Link> : '—'}
                        <br />
                        <span className="muted">{b.email}</span>
                      </td>
                      <td className="num">{money(b.amount, 'cs')}</td>
                      <td>{STATUS[b.status] ?? b.status}</td>
                    </tr>
                  ))}
                </Table>
                {!c.cancelled && c.first_day > today() && (
                  <div className="buttons">
                    <ActionButton
                      kind="danger"
                      confirm="Zrušit letní kurz? Všem se vrátí peníze na kartu, dostanou e-mail a sál se uvolní. Nelze vzít zpět."
                      action={async () => {
                        await api.post(`billing/office/summer-courses/${c.id}/cancel`)
                        courses.reload()
                      }}
                    >
                      Zrušit kurz
                    </ActionButton>
                  </div>
                )}
              </Card>
            ))}
          </>
        )}
      </Load>
    </Page>
  )
}
