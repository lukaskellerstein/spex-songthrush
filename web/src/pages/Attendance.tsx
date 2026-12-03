// A teacher marks each past lesson, student by student, and writes notes.
import { Button, Fieldset, Group, NativeSelect, Stack, Text, TextInput } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT, type Key } from '../i18n'
import { useData, type Run } from '../useData'
import { Page } from './Page'

const MARKS = ['attended', 'excused', 'not_excused', 'cancelled_teacher'] as const

interface Lesson {
  id: number
  date: string
  start: string
  end: string
  course: string
  building: string
  room: string
  status: string
  students: { student_id: number; name: string; mark: string | null; note: string }[]
}

export function Attendance() {
  const t = useT()
  const { data, error, notice, run } = useData<Lesson[]>('/api/school/my/lessons')

  return (
    <Page title="nav.attendance" error={error} notice={notice}>
      {data?.length === 0 && <Text>{t('timetable.none')}</Text>}
      {data?.map((lesson) => (
        <LessonMarks key={lesson.id} lesson={lesson} run={run} />
      ))}
    </Page>
  )
}

function LessonMarks({ lesson, run }: { lesson: Lesson; run: Run }) {
  const t = useT()
  const [students, setStudents] = useState(() =>
    lesson.students.map((s) => ({ ...s, mark: s.mark ?? '' })),
  )

  function change(id: number, values: { mark?: string; note?: string }) {
    setStudents((all) => all.map((s) => (s.student_id === id ? { ...s, ...values } : s)))
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    // A student with no mark chosen stays as they are.
    const marked = students
      .filter((s) => s.mark)
      .map(({ student_id, mark, note }) => ({ student_id, mark, note }))
    await run(() => api(`/api/school/my/lessons/${lesson.id}`, { students: marked }, 'PUT'))
  }

  const legend = `${new Date(`${lesson.date}T12:00:00`).toLocaleDateString('cs-CZ')} ${lesson.start}–${lesson.end}, ${lesson.course}, ${lesson.building}, ${lesson.room}`

  return (
    <form onSubmit={save}>
      <Fieldset legend={legend}>
        <Stack gap="xs">
          {students.map((student) => (
            <Group key={student.student_id} align="flex-end">
              <NativeSelect
                label={student.name}
                required={Boolean(student.note)}
                value={student.mark}
                data={[
                  { value: '', label: t('timetable.choose') },
                  ...MARKS.map((mark) => ({ value: mark, label: t(`mark.${mark}` as Key) })),
                ]}
                onChange={(event) => change(student.student_id, { mark: event.currentTarget.value })}
              />
              <TextInput
                aria-label={`${student.name}: ${t('attendance.note')}`}
                placeholder={t('attendance.note')}
                maxLength={2000}
                value={student.note}
                onChange={(event) => change(student.student_id, { note: event.currentTarget.value })}
              />
            </Group>
          ))}
          <Group>
            <Button type="submit">{t('save')}</Button>
          </Group>
        </Stack>
      </Fieldset>
    </form>
  )
}
