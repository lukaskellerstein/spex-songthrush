// A teacher's weekly lessons, and their own students with the parents' contacts.
import { Table, Text, Title } from '@mantine/core'
import { useT, type Key } from '../i18n'
import { useData } from '../useData'
import { Page } from './Page'

interface Classes {
  lessons: {
    id: number
    year: number
    term: number
    weekday: number
    start: string
    end: string
    course: string
    building: string
    room: string
    students: string[]
  }[]
  students: { id: number; name: string; parent_name: string; phone: string; email: string }[]
}

export function MyTimetable() {
  const t = useT()
  const { data, error } = useData<Classes>('/api/school/my/classes')

  return (
    <Page title="nav.myTimetable" error={error}>
      {data?.lessons.length === 0 && <Text>{t('timetable.none')}</Text>}
      <Table>
        <Table.Tbody>
          {data?.lessons.map((lesson) => (
            <Table.Tr key={lesson.id}>
              <Table.Td>
                {lesson.year}/{(lesson.year + 1) % 100}, {t('timetable.term')} {lesson.term}
              </Table.Td>
              <Table.Td>{t(`weekday.${lesson.weekday}` as Key)}</Table.Td>
              <Table.Td>
                {lesson.start}–{lesson.end}
              </Table.Td>
              <Table.Td>{lesson.course}</Table.Td>
              <Table.Td>
                {lesson.building}, {lesson.room}
              </Table.Td>
              <Table.Td>{lesson.students.join(', ')}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      <Title order={3}>{t('timetable.myStudents')}</Title>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('families.studentName')}</Table.Th>
            <Table.Th>{t('families.contact')}</Table.Th>
            <Table.Th>{t('field.phone')}</Table.Th>
            <Table.Th>{t('field.email')}</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {data?.students.map((student) => (
            <Table.Tr key={student.id}>
              <Table.Td>{student.name}</Table.Td>
              <Table.Td>{student.parent_name}</Table.Td>
              <Table.Td>{student.phone}</Table.Td>
              <Table.Td>{student.email}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Page>
  )
}
