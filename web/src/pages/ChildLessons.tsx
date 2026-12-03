// The coming lessons of a parent's children, in the language the parent chose.
import { Stack, Table, Text, Title } from '@mantine/core'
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
  }[]
}

export function ChildLessons() {
  const t = useT()
  const locale = useLanguage() === 'cs' ? 'cs-CZ' : 'en-GB'
  const { data, error } = useData<Child[]>('/api/school/my/timetable')
  const day = (value: string) =>
    new Date(`${value}T12:00:00`).toLocaleDateString(locale, {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    })

  return (
    <Page title="nav.lessons" error={error}>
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
                    {lesson.status !== 'planned' && t(`status.${lesson.status}` as Key)}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Stack>
      ))}
    </Page>
  )
}
