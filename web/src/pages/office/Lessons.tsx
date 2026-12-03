import { useState } from 'react'
import { DateField, RoomSelect, TeacherSelect, TimeField, roomName } from '../../components/fields'
import { LessonSummary } from '../../components/LessonSummary'
import { MarkForm } from '../../components/MarkForm'
import { ActionButton, Card, Expand, Field, Form, Load, Page } from '../../components/ui'
import { api, query } from '../../lib/api'
import { addDays, hasStarted, mondayOf, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { Lesson, Places, Teacher } from '../../lib/types'
import { WithStaff } from './common'

function OfficeLesson({
  lesson,
  teachers,
  places,
  toMove,
  onChange,
}: {
  lesson: Lesson
  teachers: Teacher[]
  places: Places
  /** A cancelled group lesson that still needs another date. */
  toMove: boolean
  onChange: () => void
}) {
  const started = hasStarted(lesson.date, lesson.start)
  const excusable = !lesson.cancelled_by && !lesson.marked && !started ? lesson.students.filter((s) => !s.excused) : []
  return (
    <li>
      <LessonSummary lesson={lesson} date teacher />
      <div className="buttons">
        {!lesson.cancelled_by && (
          <Expand label="Docházka">{() => <MarkForm lesson={lesson} onDone={onChange} />}</Expand>
        )}
        {!lesson.cancelled_by && !lesson.marked && (
          <Expand label="Zrušit lekci" kind="danger">
            {() => (
              <Form
                submit="Zrušit lekci"
                confirm="Opravdu zrušit lekci? Rodiče dostanou zprávu."
                onSubmit={async (v) => {
                  await api.post(`school/office/lessons/${lesson.id}/cancel`, { by: v.text('by'), reason: v.text('reason') })
                  onChange()
                }}
              >
                <Field label="Kdo ruší">
                  <select name="by">
                    <option value="teacher">učitel</option>
                    <option value="school">škola</option>
                  </select>
                </Field>
                <Field label="Důvod (uvidí rodiče)">
                  <input name="reason" maxLength={300} />
                </Field>
              </Form>
            )}
          </Expand>
        )}
        {excusable.length > 0 && (
          <Expand label="Omluvit za rodiče">
            {() => (
              <>
                {excusable.map((s) => (
                  <ActionButton
                    key={s.child_id}
                    confirm={`Omluvit ${s.name}? Omluvu nelze vzít zpět.`}
                    action={async () => {
                      const result = await api.post<{ in_time: boolean }>(`school/office/lessons/${lesson.id}/excuse`, {
                        child_id: s.child_id,
                      })
                      onChange()
                      return result.in_time ? 'Omluveno včas.' : 'Pozdní omluva: počítá se jako neomluven.'
                    }}
                  >
                    Omluvit: {s.name}
                  </ActionButton>
                ))}
              </>
            )}
          </Expand>
        )}
        {lesson.cancelled_by && (
          <ActionButton
            confirm="Obnovit zrušenou lekci? Pokud teprve bude, rodiče dostanou zprávu, že se koná."
            action={async () => {
              await api.post(`school/office/lessons/${lesson.id}/restore`)
              onChange()
            }}
          >
            Obnovit
          </ActionButton>
        )}
        {toMove && (
          <Expand label="Přesunout na jiný termín" kind="primary">
            {() => (
              <Form
                submit="Přesunout"
                onSubmit={async (v) => {
                  await api.post(`school/office/lessons/${lesson.id}/move`, {
                    date: v.text('date'),
                    start: v.text('start'),
                    room_id: v.text('room_id'),
                    teacher_id: v.text('teacher_id'),
                  })
                  onChange()
                  return 'Přesunuto.'
                }}
              >
                <DateField name="date" label="Nové datum" min={today()} />
                <TimeField defaultValue={lesson.start} />
                <TeacherSelect teachers={teachers} defaultValue={lesson.teacher_id} />
                <RoomSelect rooms={places.rooms} defaultValue={lesson.room_id} />
              </Form>
            )}
          </Expand>
        )}
      </div>
    </li>
  )
}

export function Lessons() {
  const monday = mondayOf(today())
  const [filter, setFilter] = useState({ first: monday, last: addDays(monday, 6), teacher_id: '', room_id: '' })
  const valid = filter.first && filter.last
  const lessons = useGet<Lesson[]>(valid ? `school/office/lessons${query(filter)}` : null)
  const toMove = useGet<Lesson[]>('school/office/lessons/to-move')
  const reload = () => {
    lessons.reload()
    toMove.reload()
  }
  const moveIds = new Set(toMove.data?.map((l) => l.id))

  return (
    <Page title="Lekce">
      <WithStaff>
        {(teachers, places) => (
          <>
            <Card title="Učitel je nemocný">
              <Expand label="Zrušit všechny jeho lekce v daných dnech" kind="danger">
                {() => (
                  <Form
                    submit="Zrušit všechny lekce"
                    confirm="Opravdu zrušit všechny nezapsané lekce učitele v těchto dnech? Rodiče dostanou zprávy."
                    onSubmit={async (v) => {
                      const result = await api.post<{ cancelled: number }>(
                        `school/office/teachers/${v.text('teacher_id')}/cancel-days`,
                        { start: v.text('start'), end: v.text('end'), reason: v.text('reason') },
                      )
                      reload()
                      return `Zrušeno lekcí: ${result.cancelled}.`
                    }}
                  >
                    <TeacherSelect teachers={teachers} />
                    <DateField name="start" label="Od" defaultValue={today()} />
                    <DateField name="end" label="Do (včetně)" defaultValue={today()} />
                    <Field label="Důvod (uvidí rodiče)">
                      <input name="reason" defaultValue="Nemoc učitele" maxLength={300} />
                    </Field>
                  </Form>
                )}
              </Expand>
            </Card>

            <Card title="Zrušené skupinové lekce k přesunutí">
              <Load of={toMove}>
                {(list) => (
                  <ul className="list">
                    {!list.length && <li className="muted">Žádné.</li>}
                    {list.map((l) => (
                      <OfficeLesson key={l.id} lesson={l} teachers={teachers} places={places} toMove onChange={reload} />
                    ))}
                  </ul>
                )}
              </Load>
            </Card>

            <Card title="Všechny lekce">
              <div className="toolbar">
                <Field label="Od">
                  <input type="date" value={filter.first} onChange={(e) => setFilter({ ...filter, first: e.target.value })} />
                </Field>
                <Field label="Do">
                  <input type="date" value={filter.last} onChange={(e) => setFilter({ ...filter, last: e.target.value })} />
                </Field>
                <Field label="Učitel">
                  <select value={filter.teacher_id} onChange={(e) => setFilter({ ...filter, teacher_id: e.target.value })}>
                    <option value="">všichni</option>
                    {teachers.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Učebna">
                  <select value={filter.room_id} onChange={(e) => setFilter({ ...filter, room_id: e.target.value })}>
                    <option value="">všechny</option>
                    {places.rooms.map((r) => (
                      <option key={r.id} value={r.id}>
                        {roomName(r)}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>
              <Load of={lessons}>
                {(list) => (
                  <ul className="list">
                    {!list.length && <li className="muted">V tomto období nejsou lekce.</li>}
                    {list.map((l) => (
                      <OfficeLesson
                        key={l.id}
                        lesson={l}
                        teachers={teachers}
                        places={places}
                        toMove={moveIds.has(l.id)}
                        onChange={reload}
                      />
                    ))}
                  </ul>
                )}
              </Load>
            </Card>
          </>
        )}
      </WithStaff>
    </Page>
  )
}
