// The coming lessons of a parent's children, which the parent can excuse, and the teachers'
// notes, in the language the parent chose.
import { Button, Stack, Table, Text, Title } from '@mantine/core'
import { api } from '../api'
import { useLanguage, useT, type Key } from '../i18n'
import { useData } from '../useData'
import { Page } from './Page'

interface Child {
  student_id: number
  name: string
  lessons: {
    id: number
    date: string
    start: string
    end: string
    course: string
    teacher: string
    building: string
    room: string
    status: 'planned' | 'cancelled_teacher' | 'cancelled_school'
    mark: string | null
    moved_from: string | null
    can_excuse: boolean
  }[]
  notes: {
    id: number
    date: string
    course: string
    teacher: string
    mark: string | null
    note: string
  }[]
}

export function ChildLessons() {
  const t = useT()
  const locale = useLanguage() === 'cs' ? 'cs-CZ' : 'en-GB'
  const { data, error, notice, run } = useData<Child[]>('/api/school/my/timetable')
  const day = (value: string) =>
    new Date(`${value}T12:00:00`).toLocaleDateString(locale, {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    })

  async function excuse(lesson: number, student: number) {
    if (!window.confirm(t('excuse.confirm'))) return
    await run(() => api(`/api/school/my/lessons/${lesson}/excuse`, { student_id: student }))
  }

  return (
    <Page title="nav.lessons" error={error} notice={notice}>
      {data?.map((child) => (
        <Stack key={child.student_id} gap="xs">
          <Title order={3}>{child.name}</Title>
          {child.lessons.length === 0 && <Text>{t('timetable.none')}</Text>}
          <Table>
            <Table.Tbody>
              {child.lessons.map((lesson) => (
                <Table.Tr key={lesson.id}>
                  <Table.Td>{day(lesson.date)}</Table.Td>
                  <Table.Td>
                    {lesson.start}–{lesson.end}
                  </Table.Td>
                  <Table.Td>{lesson.course}</Table.Td>
                  <Table.Td>{lesson.teacher}</Table.Td>
                  <Table.Td>
                    {lesson.building}, {lesson.room}
                  </Table.Td>
                  <Table.Td>
                    {lesson.status !== 'planned'
                      ? t(`status.${lesson.status}` as Key)
                      : lesson.mark && t(`mark.${lesson.mark}` as Key)}
                    {lesson.moved_from && (
                      <Text size="sm">
                        {t('lessons.movedFrom')} {day(lesson.moved_from)}
                      </Text>
                    )}
                  </Table.Td>
                  <Table.Td>
                    {lesson.can_excuse && (
                      <Button variant="subtle" onClick={() => excuse(lesson.id, child.student_id)}>
                        {t('excuse.button')}
                      </Button>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          {child.notes.length > 0 && <Title order={4}>{t('lessons.notes')}</Title>}
          {child.notes.map((note) => (
            <Text key={note.id}>
              {day(note.date)}, {note.course}, {note.teacher}: {note.note}
            </Text>
          ))}
        </Stack>
      ))}
    </Page>
  )
}
