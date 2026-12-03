import { useState } from 'react'
import { Link } from 'react-router-dom'
import { DateField, DurationSelect, RoomSelect, TeacherSelect, TimeField, WeekdaySelect } from '../../components/fields'
import { ActionButton, Badge, Card, Expand, Field, Form, Load, Page } from '../../components/ui'
import { api, query } from '../../lib/api'
import { APPLICATION_STATUS, WEEKDAYS, addDays, courseName, fmtDate, fmtMoment, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { Application, Course, Lesson, Term, TimetableSlot } from '../../lib/types'
import { WithStaff, currentTerm, termTitle, type TermsData } from './common'

function Trial({ app, onDone }: { app: Application; onDone: () => void }) {
  const lessons = useGet<Lesson[]>(
    app.course.group ? `school/office/lessons${query({ first: today(), last: addDays(today(), 120) })}` : null,
  )
  const send = async (body: object) => {
    await api.post(`school/office/applications/${app.id}/trial`, body)
    onDone()
    return 'Pozvánka odeslána.'
  }
  if (app.course.group) {
    return (
      <Load of={lessons}>
        {(list) => (
          <Form submit="Pozvat na zkušební hodinu" onSubmit={(v) => send({ lesson_id: v.text('lesson_id') })}>
            <Field label="Lekce skupiny">
              <select name="lesson_id" required defaultValue="">
                <option value="" disabled>
                  Vyberte…
                </option>
                {list
                  .filter((l) => l.course.group_course_id === app.course.group_course_id && !l.cancelled_by)
                  .map((l) => (
                    <option key={l.id} value={l.id}>
                      {fmtDate(l.date, 'cs', true)} {l.start}, {l.teacher_name} ({l.students.length} žáků)
                    </option>
                  ))}
              </select>
            </Field>
          </Form>
        )}
      </Load>
    )
  }
  return (
    <WithStaff>
      {(teachers, places) => (
        <Form
          submit="Pozvat na zkušební hodinu"
          onSubmit={(v) =>
            send({
              date: v.text('date'),
              start: v.text('start'),
              teacher_id: v.text('teacher_id'),
              room_id: v.text('room_id'),
              duration: v.number('duration'),
            })
          }
        >
          <DateField name="date" label="Datum" min={today()} />
          <TimeField />
          <DurationSelect defaultValue={30} />
          <TeacherSelect teachers={teachers} teaches={app.course.instrument ?? undefined} />
          <RoomSelect rooms={places.rooms} />
        </Form>
      )}
    </WithStaff>
  )
}

function GroupSlotChoice({ term, course }: { term: Term; course: Course }) {
  const slots = useGet<TimetableSlot[]>(`school/office/timetable${query({ term_id: term.id })}`)
  return (
    <Load of={slots}>
      {(list) => {
        const mine = list.filter((s) => s.course.group_course_id === course.group_course_id)
        if (!mine.length) {
          return (
            <p>
              Skupina v tomto pololetí nemá žádný čas. Přidejte ho v <Link to="/office/timetable">rozvrhu</Link>.
            </p>
          )
        }
        return (
          <Field label="Termín skupiny">
            <select name="slot_id" required>
              {mine.map((s) => (
                <option key={s.id} value={s.id}>
                  {WEEKDAYS.cs[s.weekday]} {s.start}, {s.teacher_name} – obsazeno {s.taken} z {s.capacity}
                </option>
              ))}
            </select>
          </Field>
        )
      }}
    </Load>
  )
}

function OfferForm({ app, onDone }: { app: Application; onDone: () => void }) {
  const terms = useGet<TermsData>('school/office/terms')
  const [chosen, setChosen] = useState('')
  return (
    <Load of={terms}>
      {(data) => {
        const open = data.terms.filter((t) => t.end >= today())
        const term = open.find((t) => t.id === chosen) ?? currentTerm(open)
        if (!term) return <p>Není zadané žádné běžící ani budoucí pololetí.</p>
        return (
          <WithStaff>
            {(teachers, places) => (
              <Form
                submit="Nabídnout místo"
                confirm="Poslat rodičům nabídku místa?"
                onSubmit={async (v) => {
                  await api.post(`school/office/applications/${app.id}/offer`, {
                    term_id: term.id,
                    start_date: v.text('start_date'),
                    ...(app.course.group
                      ? { slot_id: v.text('slot_id') || null }
                      : {
                          teacher_id: v.text('teacher_id'),
                          room_id: v.text('room_id'),
                          weekday: v.number('weekday'),
                          start: v.text('start'),
                          duration: v.number('duration'),
                        }),
                  })
                  onDone()
                  return 'Nabídka odeslána.'
                }}
              >
                <Field label="Pololetí">
                  <select value={term.id} onChange={(e) => setChosen(e.target.value)}>
                    {open.map((t) => (
                      <option key={t.id} value={t.id}>
                        {termTitle(t)}
                      </option>
                    ))}
                  </select>
                </Field>
                <DateField
                  key={term.id}
                  name="start_date"
                  label="Začíná od"
                  defaultValue={term.start > today() ? term.start : today()}
                />
                {app.course.group ? (
                  <GroupSlotChoice term={term} course={app.course} />
                ) : (
                  <>
                    <TeacherSelect teachers={teachers} teaches={app.course.instrument ?? undefined} />
                    <WeekdaySelect />
                    <TimeField />
                    <DurationSelect defaultValue={app.course.duration ?? 45} />
                    <RoomSelect rooms={places.rooms} />
                  </>
                )}
              </Form>
            )}
          </WithStaff>
        )
      }}
    </Load>
  )
}

export function ApplicationCard({ app, onChange, position }: { app: Application; onChange: () => void; position?: number }) {
  const open = ['new', 'trial', 'waiting', 'declined'].includes(app.status)
  const post = (path: string) => async () => {
    await api.post(path)
    onChange()
  }
  return (
    <Card
      title={
        <>
          {position !== undefined && `${position}. `}
          {app.child}: {courseName(app.course, 'cs', true)}{' '}
          <Badge kind={app.status === 'new' ? 'warn' : 'plain'}>{APPLICATION_STATUS[app.status]?.cs ?? app.status}</Badge>
        </>
      }
    >
      <p>
        nar. {fmtDate(app.birth_date, 'cs')} · {app.parent_name} · <a href={`mailto:${app.email}`}>{app.email}</a> ·{' '}
        <a href={`tel:${app.phone}`}>{app.phone}</a> · {app.language === 'en' ? 'anglicky' : 'česky'}
        <br />
        <span className="muted">Podáno {fmtMoment(app.sent, 'cs')}</span>
        {app.family_id && (
          <>
            {' '}
            · <Link to={`/office/families/${app.family_id}`}>karta rodiny</Link>
          </>
        )}
      </p>
      <p className="pre">
        <strong>Vhodné časy:</strong> {app.preferred_times || '—'}
        <br />
        <strong>Co umí:</strong> {app.experience || '—'}
      </p>
      {app.offer && (
        <>
          <p>
            <strong>Nabídka:</strong> {WEEKDAYS.cs[app.offer.weekday]} {app.offer.start}, {app.offer.teacher_name},{' '}
            {app.offer.building}, {app.offer.room}
          </p>
          <div className="buttons">
            <ActionButton confirm="Zapsat, že rodič nabídku PŘIJAL?" action={post(`school/office/offers/${app.offer.id}/accept`)}>
              Rodič přijal
            </ActionButton>
            <ActionButton confirm="Zapsat, že rodič nabídku ODMÍTL?" action={post(`school/office/offers/${app.offer.id}/decline`)}>
              Rodič odmítl
            </ActionButton>
            <ActionButton
              kind="danger"
              confirm="Stáhnout nabídku? Přihláška se vrátí na čekací listinu."
              action={post(`school/office/offers/${app.offer.id}/withdraw`)}
            >
              Stáhnout nabídku
            </ActionButton>
          </div>
        </>
      )}
      {open && (
        <div className="buttons">
          <Expand label="Zkušební hodina">{() => <Trial app={app} onDone={onChange} />}</Expand>
          <Expand label="Nabídnout místo">{() => <OfferForm app={app} onDone={onChange} />}</Expand>
          {app.status !== 'waiting' && (
            <ActionButton action={post(`school/office/applications/${app.id}/waitlist`)}>Na čekací listinu</ActionButton>
          )}
          <ActionButton kind="danger" confirm="Uzavřít přihlášku?" action={post(`school/office/applications/${app.id}/close`)}>
            Uzavřít
          </ActionButton>
        </div>
      )}
    </Card>
  )
}

export function Applications() {
  const applications = useGet<Application[]>('school/office/applications')
  const [filter, setFilter] = useState('open')
  return (
    <Page title="Přihlášky">
      <div className="toolbar">
        <Field label="Zobrazit">
          <select value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="open">k vyřízení (nové, zkušební, nabídnuté, odmítnuté)</option>
            <option value="all">všechny</option>
            {Object.entries(APPLICATION_STATUS).map(([key, name]) => (
              <option key={key} value={key}>
                {name.cs}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <Load of={applications}>
        {(list) => {
          const shown = list.filter((a) =>
            filter === 'all' ? true : filter === 'open' ? ['new', 'trial', 'offered', 'declined'].includes(a.status) : a.status === filter,
          )
          if (!shown.length) return <p className="muted">Žádné přihlášky.</p>
          return (
            <>
              {shown.map((a) => (
                <ApplicationCard key={a.id} app={a} onChange={applications.reload} />
              ))}
            </>
          )
        }}
      </Load>
    </Page>
  )
}

export function WaitingList() {
  const waiting = useGet<{ course: Course; free_places: number | null; applications: Application[] }[]>(
    'school/office/waiting-list',
  )
  return (
    <Page title="Čekací listina" intro="Kdo se přihlásil dřív, je první.">
      <Load of={waiting}>
        {(list) => {
          if (!list.length) return <p className="muted">Nikdo nečeká.</p>
          return (
            <>
              {list.map((group) => (
                <section key={group.course.instrument ?? group.course.group_course_id}>
                  <h2>
                    {courseName(group.course, 'cs')}{' '}
                    {group.free_places !== null && (
                      <Badge kind={group.free_places > 0 ? 'ok' : 'plain'}>volných míst: {group.free_places}</Badge>
                    )}
                  </h2>
                  {group.applications.map((a, i) => (
                    <ApplicationCard key={a.id} app={a} position={i + 1} onChange={waiting.reload} />
                  ))}
                </section>
              ))}
            </>
          )
        }}
      </Load>
    </Page>
  )
}
