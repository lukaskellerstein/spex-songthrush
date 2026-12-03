// The director and the office see how the school is doing.
import { Group, NativeSelect, Table, Text, TextInput, Title } from '@mantine/core'
import { useState, type ReactNode } from 'react'
import { useT, type Key } from '../i18n'
import { useData } from '../useData'
import type { Invoice } from './Invoices'
import { Page } from './Page'

interface Course {
  instrument_id: number | null
  group_id: number | null
  name: string
}

interface CourseCount extends Course {
  students: number
  waiting: number
}

interface Outcomes extends Course {
  took_place: number
  excused: number
  not_excused: number
  cancelled: number
}

interface Week {
  rooms: {
    room_id: number
    building: string
    room: string
    booked_minutes: number
    open_minutes: number
    percent: number
  }[]
}

interface Hours {
  unmarked: number
  teachers: { teacher_id: string; name: string; individual_minutes: number; group_minutes: number }[]
}

interface Owed {
  total: number
  invoices: Invoice[]
}

const czech = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString('cs-CZ')
const inHours = (minutes: number) => (minutes / 60).toLocaleString('cs-CZ', { maximumFractionDigits: 2 })
const key = (c: Course) => `${c.instrument_id}-${c.group_id}`

// Today as the browser has it, "2026-12-03".
function today() {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

function Rows(props: { heads: Key[]; rows: { id: string | number; cells: ReactNode[] }[] }) {
  const t = useT()
  return (
    <Table>
      <Table.Thead>
        <Table.Tr>
          {props.heads.map((head) => (
            <Table.Th key={head}>{t(head)}</Table.Th>
          ))}
        </Table.Tr>
      </Table.Thead>
      <Table.Tbody>
        {props.rows.map((row) => (
          <Table.Tr key={row.id}>
            {row.cells.map((cell, index) => (
              <Table.Td key={index}>{cell}</Table.Td>
            ))}
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  )
}

function Courses({ year, term }: { year: number; term: string }) {
  const t = useT()
  const students = useData<CourseCount[]>(`/api/school/numbers/students/${year}/${term}`)
  const outcomes = useData<Outcomes[]>(`/api/school/numbers/outcomes/${year}/${term}`)
  // A year that the office has not set up has no numbers.
  if (students.error) return <Text>{t(students.error)}</Text>
  return (
    <>
      <Title order={3}>{t('numbers.students')}</Title>
      <Rows
        heads={['timetable.course', 'numbers.studentCount', 'numbers.waiting']}
        rows={(students.data ?? []).map((c) => ({
          id: key(c),
          cells: [c.name, c.students, c.waiting],
        }))}
      />
      <Title order={3}>{t('numbers.outcomes')}</Title>
      <Rows
        heads={[
          'timetable.course',
          'numbers.tookPlace',
          'numbers.excused',
          'numbers.notExcused',
          'numbers.cancelled',
        ]}
        rows={(outcomes.data ?? []).map((c) => ({
          id: key(c),
          cells: [c.name, c.took_place, c.excused, c.not_excused, c.cancelled],
        }))}
      />
    </>
  )
}

function Rooms({ day }: { day: string }) {
  const week = useData<Week>(`/api/school/numbers/rooms/${day}`)
  return (
    <Rows
      heads={['rooms.name', 'numbers.booked', 'numbers.open', 'numbers.full']}
      rows={(week.data?.rooms ?? []).map((r) => ({
        id: r.room_id,
        cells: [
          `${r.building}, ${r.room}`,
          inHours(r.booked_minutes),
          inHours(r.open_minutes),
          `${r.percent} %`,
        ],
      }))}
    />
  )
}

function TeacherHours({ month }: { month: string }) {
  const t = useT()
  const [year, number] = month.split('-').map(Number)
  const hours = useData<Hours>(`/api/school/numbers/hours/${year}/${number}`)
  return (
    <>
      {!!hours.data?.unmarked && (
        <Text>
          {t('numbers.unmarked')}: {hours.data.unmarked}
        </Text>
      )}
      <Rows
        heads={['timetable.teacher', 'numbers.individualHours', 'numbers.groupHours']}
        rows={(hours.data?.teachers ?? []).map((row) => ({
          id: row.teacher_id,
          cells: [row.name, inHours(row.individual_minutes), inHours(row.group_minutes)],
        }))}
      />
    </>
  )
}

export function Numbers() {
  const t = useT()
  const now = today()
  const [thisYear, thisMonth] = now.split('-').map(Number) as [number, number]
  const [year, setYear] = useState(String(thisMonth >= 9 ? thisYear : thisYear - 1))
  const [term, setTerm] = useState(thisMonth >= 9 || thisMonth === 1 ? '1' : '2')
  const [day, setDay] = useState(now)
  const [month, setMonth] = useState(now.slice(0, 7))
  const owed = useData<Owed>('/api/billing/owed')

  return (
    <Page title="nav.numbers" error={owed.error}>
      <Group>
        <TextInput
          type="number"
          label={t('numbers.year')}
          value={year}
          onChange={(event) => setYear(event.currentTarget.value)}
        />
        <NativeSelect
          label={t('timetable.term')}
          data={['1', '2']}
          value={term}
          onChange={(event) => setTerm(event.currentTarget.value)}
        />
      </Group>
      {year.length === 4 && <Courses key={`${year}-${term}`} year={Number(year)} term={term} />}

      <Title order={3}>{t('numbers.rooms')}</Title>
      <TextInput
        type="date"
        label={t('numbers.day')}
        value={day}
        onChange={(event) => setDay(event.currentTarget.value)}
      />
      {day && <Rooms key={day} day={day} />}

      <Title order={3}>{t('numbers.hours')}</Title>
      <TextInput
        type="month"
        label={t('pay.month')}
        value={month}
        onChange={(event) => setMonth(event.currentTarget.value)}
      />
      {month && <TeacherHours key={month} month={month} />}

      <Title order={3}>{t('numbers.owed')}</Title>
      <Text>
        {t('numbers.totalOwed')}: {owed.data?.total.toLocaleString('cs-CZ')} Kč
      </Text>
      <Rows
        heads={['numbers.invoice', 'numbers.family', 'numbers.due', 'numbers.stillOwed']}
        rows={(owed.data?.invoices ?? []).map((i) => ({
          id: i.id,
          cells: [i.number, i.family, czech(i.due_on), `${i.owed.toLocaleString('cs-CZ')} Kč`],
        }))}
      />
    </Page>
  )
}
