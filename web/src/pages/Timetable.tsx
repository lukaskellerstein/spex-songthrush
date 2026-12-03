// The office plans the weekly lessons of a term, by weekday, room and teacher.
import { Button, Checkbox, Fieldset, Group, NativeSelect, Stack, Table, Text, TextInput } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT, type Key } from '../i18n'
import { useData, type Run } from '../useData'
import type { Family } from './Families'
import type { Building } from './HoursForm'
import { Page } from './Page'
import type { Teacher } from './Teachers'

interface Weekly {
  id: number
  year: number
  term: 1 | 2
  weekday: number
  start: string
  end: string
  teacher_id: string
  room_id: number
  instrument_id: number | null
  length_minutes: number | null
  group_id: number | null
  students: { student_id: number; starts_on: string }[]
}

interface Year {
  year: number
  label: string
  term1_end: string
}

interface Named {
  id: number
  name: string
}

interface Courses {
  instruments: Named[]
  lengths: number[]
  groups: Named[]
}

interface Lists {
  courses: Courses
  teachers: Teacher[]
  buildings: (Building & { rooms: Named[] })[]
  families: Family[]
}

export function Timetable() {
  const years = useData<Year[]>('/api/school/years')
  const courses = useData<Courses>('/api/school/courses')
  const teachers = useData<Teacher[]>('/api/school/teachers')
  const buildings = useData<Lists['buildings']>('/api/school/buildings')
  const families = useData<Family[]>('/api/school/families')
  const [chosenYear, setYear] = useState<number>()
  const [chosenTerm, setTerm] = useState<1 | 2>()

  const today = new Date().toISOString().slice(0, 10)
  // The school year that runs now, or the latest one.
  const running = years.data?.filter((y) => `${y.year}-08-01` <= today).at(-1) ?? years.data?.at(-1)
  const year = years.data?.find((y) => y.year === chosenYear) ?? running
  const term = chosenTerm ?? (year && today > year.term1_end ? 2 : 1)
  const lists =
    courses.data && teachers.data && buildings.data && families.data
      ? {
          courses: courses.data,
          teachers: teachers.data,
          buildings: buildings.data,
          families: families.data,
        }
      : undefined

  if (year && lists) {
    return (
      <Term key={`${year.year}-${term}`} year={year.year} term={term} lists={lists}>
        <TermChoice
          years={years.data ?? []}
          year={year.year}
          term={term}
          onYear={setYear}
          onTerm={setTerm}
        />
      </Term>
    )
  }
  const error = years.error ?? courses.error ?? teachers.error ?? buildings.error ?? families.error
  return (
    <Page title="nav.timetable" error={error}>
      {years.data?.length === 0 && <NoYear />}
    </Page>
  )
}

function NoYear() {
  const t = useT()
  return <Text>{t('prices.noYear')}</Text>
}

function TermChoice(props: {
  years: Year[]
  year: number
  term: number
  onYear: (year: number) => void
  onTerm: (term: 1 | 2) => void
}) {
  const t = useT()
  return (
    <Group>
      <NativeSelect
        label={t('prices.year')}
        value={String(props.year)}
        data={props.years.map((y) => ({ value: String(y.year), label: y.label }))}
        onChange={(event) => props.onYear(Number(event.currentTarget.value))}
      />
      <NativeSelect
        label={t('timetable.term')}
        value={String(props.term)}
        data={['1', '2']}
        onChange={(event) => props.onTerm(event.currentTarget.value === '2' ? 2 : 1)}
      />
    </Group>
  )
}

function Term(props: {
  year: number
  term: 1 | 2
  lists: Lists
  children: React.ReactNode
}) {
  const { year, term, lists } = props
  const t = useT()
  const { data, error, notice, run } = useData<Weekly[]>(
    `/api/school/timetable?year=${year}&term=${term}`,
  )
  const [open, setOpen] = useState<number | 'new'>()
  const [teacher, setTeacher] = useState('')

  const rooms = new Map(
    lists.buildings.flatMap((b) => b.rooms.map((r) => [r.id, `${b.name}, ${r.name}`] as const)),
  )
  const students = new Map(lists.families.flatMap((f) => f.students.map((s) => [s.id, s.name])))
  const course = (lesson: Weekly) =>
    lesson.group_id
      ? lists.courses.groups.find((g) => g.id === lesson.group_id)?.name
      : lists.courses.instruments.find((i) => i.id === lesson.instrument_id)?.name
  const shown = (data ?? []).filter((lesson) => !teacher || lesson.teacher_id === teacher)
  const opened = data?.find((lesson) => lesson.id === open)

  return (
    <Page title="nav.timetable" error={error} notice={notice}>
      {props.children}
      <Group align="flex-end">
        <NativeSelect
          label={t('timetable.filterTeacher')}
          value={teacher}
          data={[
            { value: '', label: t('timetable.allTeachers') },
            ...lists.teachers.map((one) => ({ value: one.id, label: one.name })),
          ]}
          onChange={(event) => setTeacher(event.currentTarget.value)}
        />
        <Button onClick={() => setOpen('new')}>{t('timetable.new')}</Button>
      </Group>
      {open === 'new' && (
        <LessonForm
          key="new"
          year={year}
          term={term}
          lists={lists}
          run={run}
          onDone={() => setOpen(undefined)}
        />
      )}
      {opened && (
        <LessonForm
          key={opened.id}
          year={year}
          term={term}
          lists={lists}
          lesson={opened}
          run={run}
          onDone={() => setOpen(undefined)}
        />
      )}
      {[0, 1, 2, 3, 4, 5, 6].map((weekday) => {
        const day = shown
          .filter((lesson) => lesson.weekday === weekday)
          .sort(
            (a, b) =>
              (rooms.get(a.room_id) ?? '').localeCompare(rooms.get(b.room_id) ?? '') ||
              a.start.localeCompare(b.start),
          )
        if (!day.length) return null
        return (
          <Stack key={weekday} gap={4}>
            <Text fw={700}>{t(`weekday.${weekday}` as Key)}</Text>
            <Table>
              <Table.Tbody>
                {day.map((lesson) => (
                  <Table.Tr key={lesson.id}>
                    <Table.Td>{rooms.get(lesson.room_id)}</Table.Td>
                    <Table.Td>
                      {lesson.start}–{lesson.end}
                    </Table.Td>
                    <Table.Td>{course(lesson)}</Table.Td>
                    <Table.Td>{lists.teachers.find((x) => x.id === lesson.teacher_id)?.name}</Table.Td>
                    <Table.Td>
                      {lesson.students.map((s) => students.get(s.student_id)).join(', ')}
                    </Table.Td>
                    <Table.Td>
                      <Button variant="subtle" onClick={() => setOpen(lesson.id)}>
                        {t('edit')}
                      </Button>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Stack>
        )
      })}
    </Page>
  )
}

function LessonForm(props: {
  year: number
  term: 1 | 2
  lists: Lists
  lesson?: Weekly
  run: Run
  onDone: () => void
}) {
  const { lists, lesson, run } = props
  const t = useT()
  const [form, setForm] = useState({
    course: lesson
      ? lesson.group_id
        ? `group-${lesson.group_id}`
        : `instrument-${lesson.instrument_id}`
      : '',
    length: String(lesson?.length_minutes ?? 45),
    teacher_id: lesson?.teacher_id ?? '',
    room_id: lesson ? String(lesson.room_id) : '',
    weekday: String(lesson?.weekday ?? 0),
    start: lesson?.start ?? '',
  })
  // The chosen students, each with the day they start (empty: the usual day).
  const [chosen, setChosen] = useState<Record<number, string>>(() =>
    Object.fromEntries((lesson?.students ?? []).map((s) => [s.student_id, s.starts_on])),
  )
  const [kind, courseId] = form.course.split('-')
  const group = kind === 'group'
  const students = lists.families.flatMap((family) => family.students)
  const ids = Object.keys(chosen).map(Number)

  const field = (name: keyof typeof form) => ({
    value: form[name],
    onChange: (event: { currentTarget: { value: string } }) => {
      const value = event.currentTarget.value
      setForm((current) => ({ ...current, [name]: value }))
    },
  })

  function toggle(id: number, on: boolean) {
    setChosen((all) => {
      const next = group ? { ...all } : {}
      if (on) next[id] = all[id] ?? ''
      else delete next[id]
      return next
    })
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    const body = {
      year: props.year,
      term: props.term,
      weekday: Number(form.weekday),
      start: form.start,
      teacher_id: form.teacher_id,
      room_id: Number(form.room_id),
      instrument_id: group ? null : Number(courseId),
      length_minutes: group ? null : Number(form.length),
      group_id: group ? Number(courseId) : null,
      students: ids.map((id) => ({ student_id: id, starts_on: chosen[id] || null })),
    }
    const saved = await run(() =>
      lesson
        ? api(`/api/school/timetable/${lesson.id}`, body, 'PUT')
        : api('/api/school/timetable', body),
    )
    if (saved) props.onDone()
  }

  async function remove() {
    if (!lesson || !window.confirm(t('timetable.confirmRemove'))) return
    const removed = await run(() => api(`/api/school/timetable/${lesson.id}`, undefined, 'DELETE'))
    if (removed) props.onDone()
  }

  const choose = { value: '', label: t('timetable.choose') }

  return (
    <form onSubmit={save}>
      <Fieldset legend={t(lesson ? 'timetable.change' : 'timetable.new')}>
        <Stack gap="xs">
          <Group align="flex-end">
            <NativeSelect
              required
              label={t('timetable.course')}
              data={[
                choose,
                ...lists.courses.instruments.map((i) => ({
                  value: `instrument-${i.id}`,
                  label: i.name,
                })),
                ...lists.courses.groups.map((g) => ({ value: `group-${g.id}`, label: g.name })),
              ]}
              {...field('course')}
            />
            {!group && (
              <NativeSelect
                label={t('courses.length_minutes')}
                data={lists.courses.lengths.map(String)}
                {...field('length')}
              />
            )}
            <NativeSelect
              required
              label={t('timetable.teacher')}
              data={[
                choose,
                ...lists.teachers
                  .filter((one) => one.active)
                  .map((one) => ({ value: one.id, label: one.name })),
              ]}
              {...field('teacher_id')}
            />
            <NativeSelect
              required
              label={t('rooms.name')}
              data={[
                choose,
                ...lists.buildings.flatMap((b) =>
                  b.rooms.map((r) => ({ value: String(r.id), label: `${b.name}, ${r.name}` })),
                ),
              ]}
              {...field('room_id')}
            />
            <NativeSelect
              label={t('timetable.weekday')}
              data={[0, 1, 2, 3, 4, 5, 6].map((d) => ({
                value: String(d),
                label: t(`weekday.${d}` as Key),
              }))}
              {...field('weekday')}
            />
            <TextInput required type="time" label={t('timetable.start')} {...field('start')} />
          </Group>
          <NativeSelect
            label={t('timetable.addStudent')}
            value=""
            data={[
              choose,
              ...students
                .filter((s) => !ids.includes(s.id))
                .map((s) => ({ value: String(s.id), label: s.name })),
            ]}
            onChange={(event) => {
              const id = Number(event.currentTarget.value)
              if (id) toggle(id, true)
            }}
          />
          {ids.map((id) => {
            const name = students.find((s) => s.id === id)?.name ?? ''
            return (
              <Group key={id}>
                <Checkbox label={name} checked onChange={() => toggle(id, false)} />
                <TextInput
                  type="date"
                  aria-label={`${name}: ${t('timetable.startsOn')}`}
                  value={chosen[id]}
                  onChange={(event) => {
                    const value = event.currentTarget.value
                    setChosen((all) => ({ ...all, [id]: value }))
                  }}
                />
              </Group>
            )
          })}
          <Group>
            <Button type="submit">{t(lesson ? 'save' : 'add')}</Button>
            {lesson && (
              <Button color="red" variant="subtle" onClick={remove}>
                {t('remove')}
              </Button>
            )}
            <Button variant="subtle" onClick={props.onDone}>
              {t('timetable.close')}
            </Button>
          </Group>
        </Stack>
      </Fieldset>
    </form>
  )
}
