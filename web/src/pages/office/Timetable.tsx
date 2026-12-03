import { useState } from 'react'
import { DateField, RoomSelect, TeacherSelect, TimeField, WeekdaySelect, roomName } from '../../components/fields'
import { Card, Expand, Field, Form, Load, Page } from '../../components/ui'
import { api, query } from '../../lib/api'
import { WEEKDAYS, courseName, endTime, fmtDate, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { GroupCourse, Places, Teacher, Term, TimetableSlot } from '../../lib/types'
import { WithStaff, WithTerm } from './common'

function SlotCard({
  slot,
  term,
  teachers,
  places,
  onChange,
}: {
  slot: TimetableSlot
  term: Term
  teachers: Teacher[]
  places: Places
  onChange: () => void
}) {
  const active = slot.students.filter((s) => !s.to || s.to >= today())
  const first = term.start > today() ? term.start : today()
  return (
    <li>
      <p>
        <strong>
          {slot.start}–{endTime(slot.start, slot.duration)}
        </strong>{' '}
        {courseName(slot.course, 'cs')}
        {slot.course.group && ` (${slot.taken}/${slot.capacity})`}
        <br />
        {slot.teacher_name} · {slot.building}, {slot.room}
        <br />
        <span className="muted">
          {active.map((s) => s.name).join(', ') || 'bez žáků'}
          {slot.end_date && ` · končí ${fmtDate(slot.end_date, 'cs')}`}
        </span>
      </p>
      {term.end >= today() && !(slot.end_date && slot.end_date < today()) && (
        <Expand label="Změnit">
          {() => (
            <Form
              submit="Uložit změnu"
              onSubmit={async (v) => {
                await api.patch(`school/office/slots/${slot.id}`, {
                  from_date: v.text('from_date'),
                  teacher_id: v.text('teacher_id'),
                  room_id: v.text('room_id'),
                  weekday: v.number('weekday'),
                  start: v.text('start'),
                })
                onChange()
                return 'Změněno.'
              }}
            >
              <DateField name="from_date" label="Platí od" defaultValue={first} min={first} max={term.end} />
              <TeacherSelect
                teachers={teachers}
                teaches={slot.course.instrument ?? undefined}
                defaultValue={slot.teacher_id}
              />
              <RoomSelect rooms={places.rooms} defaultValue={slot.room_id} />
              <WeekdaySelect defaultValue={slot.weekday} />
              <TimeField defaultValue={slot.start} />
            </Form>
          )}
        </Expand>
      )}
    </li>
  )
}

function AddGroupSlot({ term, teachers, places, onDone }: { term: Term; teachers: Teacher[]; places: Places; onDone: () => void }) {
  const courses = useGet<GroupCourse[]>('school/office/group-courses')
  const [courseId, setCourseId] = useState('')
  return (
    <Load of={courses}>
      {(list) => (
        <Form
          submit="Přidat termín skupiny"
          onSubmit={async (v) => {
            await api.post('school/office/slots', {
              term_id: term.id,
              group_course_id: courseId,
              teacher_id: v.text('teacher_id'),
              room_id: v.text('room_id'),
              weekday: v.number('weekday'),
              start: v.text('start'),
            })
            onDone()
            return 'Termín přidán a lekce vytvořeny.'
          }}
        >
          <Field label="Skupinový kurz">
            <select required value={courseId} onChange={(e) => setCourseId(e.target.value)}>
              <option value="" disabled>
                Vyberte…
              </option>
              {list
                .filter((c) => c.active)
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name_cs} ({c.duration} min, až {c.capacity})
                  </option>
                ))}
            </select>
          </Field>
          <TeacherSelect teachers={teachers} teaches={list.find((c) => c.id === courseId)?.kind} />
          <RoomSelect rooms={places.rooms} />
          <WeekdaySelect />
          <TimeField />
        </Form>
      )}
    </Load>
  )
}

function TermTimetable({ term }: { term: Term }) {
  const slots = useGet<TimetableSlot[]>(`school/office/timetable${query({ term_id: term.id })}`)
  const [filter, setFilter] = useState({ teacher: '', room: '', building: '' })
  return (
    <WithStaff>
      {(teachers, places) => (
        <>
          <div className="toolbar">
            <Field label="Učitel">
              <select value={filter.teacher} onChange={(e) => setFilter({ ...filter, teacher: e.target.value })}>
                <option value="">všichni</option>
                {teachers.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Budova">
              <select value={filter.building} onChange={(e) => setFilter({ ...filter, building: e.target.value, room: '' })}>
                <option value="">obě / všechny</option>
                {places.buildings.map((b) => (
                  <option key={b.id} value={b.name}>
                    {b.name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Učebna">
              <select value={filter.room} onChange={(e) => setFilter({ ...filter, room: e.target.value })}>
                <option value="">všechny</option>
                {places.rooms
                  .filter((r) => !filter.building || r.building === filter.building)
                  .map((r) => (
                    <option key={r.id} value={r.id}>
                      {roomName(r)}
                    </option>
                  ))}
              </select>
            </Field>
          </div>
          {term.end >= today() && (
            <Expand label="Přidat týdenní termín skupiny">
              {() => <AddGroupSlot term={term} teachers={teachers} places={places} onDone={slots.reload} />}
            </Expand>
          )}
          <p className="muted">Individuální termíny vznikají přijetím nabídky v Přihláškách.</p>
          <Load of={slots}>
            {(list) => {
              const shown = list.filter(
                (s) =>
                  (!filter.teacher || s.teacher_id === filter.teacher) &&
                  (!filter.room || s.room_id === filter.room) &&
                  (!filter.building || s.building === filter.building),
              )
              if (!shown.length) return <p className="muted">Žádné termíny.</p>
              return (
                <div className="week">
                  {WEEKDAYS.cs.map((day, i) => {
                    const mine = shown.filter((s) => s.weekday === i)
                    if (!mine.length) return null
                    return (
                      <Card key={day} title={day}>
                        <ul className="list">
                          {mine.map((s) => (
                            <SlotCard key={s.id} slot={s} term={term} teachers={teachers} places={places} onChange={slots.reload} />
                          ))}
                        </ul>
                      </Card>
                    )
                  })}
                </div>
              )
            }}
          </Load>
        </>
      )}
    </WithStaff>
  )
}

export function Timetable() {
  return (
    <Page title="Týdenní rozvrh">
      <WithTerm>{(term) => <TermTimetable term={term} />}</WithTerm>
    </Page>
  )
}
