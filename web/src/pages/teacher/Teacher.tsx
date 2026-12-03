import { useState } from 'react'
import { LessonSummary } from '../../components/LessonSummary'
import { MarkForm } from '../../components/MarkForm'
import { AvailabilityEditor } from '../../components/Availability'
import { DateField, DurationSelect, RoomSelect, TimeField } from '../../components/fields'
import { ActionButton, Badge, Card, Expand, Form, Load, Page, Table } from '../../components/ui'
import { api, query } from '../../lib/api'
import { WEEKDAYS, addDays, endTime, fmtDate, hasStarted, mondayOf, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { Availability, Lesson, Place, Places } from '../../lib/types'

function TeacherLesson({ lesson, onChange, date }: { lesson: Lesson; onChange: () => void; date?: boolean }) {
  return (
    <li>
      <LessonSummary lesson={lesson} date={date} />
      {!lesson.cancelled_by && (
        <Expand
          label={hasStarted(lesson.date, lesson.start) ? (lesson.marked ? 'Upravit docházku' : 'Zapsat docházku') : 'Zrušit lekci'}
          kind={!lesson.marked && hasStarted(lesson.date, lesson.start) ? 'primary' : undefined}
        >
          {() => <MarkForm lesson={lesson} onDone={onChange} />}
        </Expand>
      )}
    </li>
  )
}

export function TeacherWeek() {
  const [monday, setMonday] = useState(() => mondayOf(today()))
  const now = today()
  const week = useGet<Lesson[]>(`school/teacher/lessons${query({ first: monday, last: addDays(monday, 6) })}`)
  const todays = useGet<Lesson[]>(`school/teacher/lessons${query({ first: now, last: now })}`)
  const reload = () => {
    week.reload()
    todays.reload()
  }

  return (
    <Page title="Moje lekce">
      <Card title={`Dnes, ${fmtDate(now, 'cs', true)}`} className="today">
        <Load of={todays}>
          {(list) =>
            list.length ? (
              <ul className="list">
                {list.map((l) => (
                  <TeacherLesson key={l.id} lesson={l} onChange={reload} />
                ))}
              </ul>
            ) : (
              <p className="muted">Dnes neučíte.</p>
            )
          }
        </Load>
      </Card>

      <h2>
        Týden {fmtDate(monday, 'cs')} – {fmtDate(addDays(monday, 6), 'cs')}
      </h2>
      <div className="toolbar">
        <button type="button" onClick={() => setMonday(addDays(monday, -7))}>
          ← Předchozí
        </button>
        <button type="button" onClick={() => setMonday(mondayOf(now))}>
          Tento týden
        </button>
        <button type="button" onClick={() => setMonday(addDays(monday, 7))}>
          Další →
        </button>
      </div>
      <Load of={week}>
        {(list) => {
          if (!list.length) return <p className="muted">V tomto týdnu žádné lekce.</p>
          const days = [...new Set(list.map((l) => l.date))]
          return (
            <>
              {days.map((day) => (
                <Card key={day} title={fmtDate(day, 'cs', true)}>
                  <ul className="list">
                    {list
                      .filter((l) => l.date === day)
                      .map((l) => (
                        <TeacherLesson key={l.id} lesson={l} onChange={reload} />
                      ))}
                  </ul>
                </Card>
              ))}
            </>
          )
        }}
      </Load>
    </Page>
  )
}

export function TeacherUnmarked() {
  const unmarked = useGet<Lesson[]>('school/teacher/unmarked')
  return (
    <Page title="Nezapsané lekce">
      <Load of={unmarked}>
        {(list) =>
          list.length ? (
            <div className="card">
              <ul className="list">
                {list.map((l) => (
                  <TeacherLesson key={l.id} lesson={l} onChange={unmarked.reload} date />
                ))}
              </ul>
            </div>
          ) : (
            <p>Všechno je zapsané.</p>
          )
        }
      </Load>
    </Page>
  )
}

interface MyStudent {
  child_id: string
  name: string
  parent: string
  phone: string
  email: string
  notes: { date: string; note: string }[]
}

export function TeacherStudents() {
  const students = useGet<MyStudent[]>('school/teacher/students')
  return (
    <Page title="Moji žáci">
      <Load of={students}>
        {(list) => (
          <>
            {!list.length && <p className="muted">Zatím žádní žáci.</p>}
            {list.map((s) => (
              <Card key={s.child_id} title={s.name}>
                <p>
                  {s.parent}
                  <br />
                  {s.phone && <a href={`tel:${s.phone}`}>{s.phone}</a>} · <a href={`mailto:${s.email}`}>{s.email}</a>
                </p>
                {s.notes.length > 0 && (
                  <Expand label={`Poznámky (${s.notes.length})`}>
                    {() => (
                      <ul className="list">
                        {s.notes.map((n, i) => (
                          <li key={i} className="pre">
                            <strong>{fmtDate(n.date, 'cs')}</strong> {n.note}
                          </li>
                        ))}
                      </ul>
                    )}
                  </Expand>
                )}
              </Card>
            ))}
          </>
        )}
      </Load>
    </Page>
  )
}

interface TeacherMe {
  id: string
  name: string
  phone: string
  teaches: string[]
  availability: Availability[]
  free_times: (Place & { id: string; date: string; start: string; duration: number; booked: boolean })[]
}

export function TeacherFreeTimes() {
  const me = useGet<TeacherMe>('school/teacher/me')
  const places = useGet<Places>('school/places')
  return (
    <Page
      title="Volné termíny pro náhradní hodiny"
      intro="Rodiče si je mohou objednat nejpozději 24 hodin předem. Náhradní hodina musí být stejně dlouhá jako zmeškaná."
    >
      <Card title="Nabídnout nový termín">
        <Load of={places}>
          {(p) => (
            <Form
              submit="Přidat termín"
              onSubmit={async (v) => {
                await api.post('school/teacher/free-times', {
                  room_id: v.text('room_id'),
                  date: v.text('date'),
                  start: v.text('start'),
                  duration: v.number('duration'),
                })
                me.reload()
                return 'Termín přidán.'
              }}
            >
              <DateField name="date" label="Datum" min={today()} />
              <TimeField />
              <DurationSelect />
              <RoomSelect rooms={p.rooms} />
            </Form>
          )}
        </Load>
      </Card>
      <Load of={me}>
        {(data) => (
          <Table head={['Datum', 'Čas', 'Místo', 'Stav', '']} empty="Nenabízíte žádné termíny.">
            {data.free_times.map((f) => (
              <tr key={f.id}>
                <td>{fmtDate(f.date, 'cs', true)}</td>
                <td>
                  {f.start}–{endTime(f.start, f.duration)}
                </td>
                <td>
                  {f.building}, {f.room}
                </td>
                <td>{f.booked ? <Badge kind="ok">objednáno</Badge> : <Badge>volné</Badge>}</td>
                <td>
                  {!f.booked && (
                    <ActionButton
                      kind="danger"
                      confirm="Odebrat tento volný termín?"
                      action={async () => {
                        await api.delete(`school/teacher/free-times/${f.id}`)
                        me.reload()
                      }}
                    >
                      Odebrat
                    </ActionButton>
                  )}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Load>
    </Page>
  )
}

export function TeacherAvailability() {
  const me = useGet<TeacherMe>('school/teacher/me')
  const places = useGet<Places>('school/places')
  return (
    <Page title="Kdy mohu učit" intro="Pro každou budovu a den v týdnu. Kancelář plánuje lekce jen do těchto hodin.">
      <Load of={me}>
        {(data) => (
          <Load of={places}>
            {(p) => (
              <>
                <Card title="Otevírací doba budov">
                  {p.buildings.map((b) => (
                    <p key={b.id}>
                      <strong>{b.name}:</strong>{' '}
                      {Object.entries(b.hours)
                        .map(([day, [from, to]]) => `${WEEKDAYS.cs[Number(day)]} ${from}–${to}`)
                        .join(', ')}
                    </p>
                  ))}
                </Card>
                <AvailabilityEditor teacherId={data.id} initial={data.availability} buildings={p.buildings} />
              </>
            )}
          </Load>
        )}
      </Load>
    </Page>
  )
}
