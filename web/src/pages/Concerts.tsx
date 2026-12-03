// The office plans a concert with its program, and sees who may be photographed.
import { Button, Fieldset, Group, NativeSelect, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import { useData } from '../useData'
import type { Family } from './Families'
import type { Building } from './HoursForm'
import { Page } from './Page'
import type { Teacher } from './Teachers'

interface Concert {
  id: number
  date: string
  start: string
  end: string
  building: string
  room: string
  program: { student_id: number; student: string; piece: string; teacher: string; photo: boolean }[]
}

type Rooms = (Building & { rooms: { id: number; name: string }[] })[]

const written = (value: string) => new Date(`${value}T12:00:00`).toLocaleDateString('cs-CZ')
const EMPTY = { student_id: '', piece: '', teacher_id: '' }

export function Concerts() {
  const t = useT()
  const teachers = useData<Teacher[]>('/api/school/teachers')
  const buildings = useData<Rooms>('/api/school/buildings')
  const families = useData<Family[]>('/api/school/families')
  const { data, error, notice, run } = useData<Concert[]>('/api/school/concerts')
  const [when, setWhen] = useState({ date: '', start: '', end: '', room_id: '' })
  const [program, setProgram] = useState([EMPTY])

  const field = (name: keyof typeof when) => ({
    value: when[name],
    onChange: (event: { currentTarget: { value: string } }) => {
      const value = event.currentTarget.value
      setWhen((current) => ({ ...current, [name]: value }))
    },
  })
  const item = (index: number, name: keyof typeof EMPTY) => ({
    value: program[index][name],
    onChange: (event: { currentTarget: { value: string } }) => {
      const value = event.currentTarget.value
      setProgram((rows) => rows.map((row, i) => (i === index ? { ...row, [name]: value } : row)))
    },
  })
  const choose = { value: '', label: t('timetable.choose') }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (!window.confirm(t('concerts.confirm'))) return
    const saved = await run(() =>
      api('/api/school/concerts', {
        ...when,
        room_id: Number(when.room_id),
        program: program.map((row) => ({ ...row, student_id: Number(row.student_id) })),
      }),
    )
    if (saved) setProgram([EMPTY])
  }

  return (
    <Page
      title="nav.concerts"
      error={error ?? teachers.error ?? buildings.error ?? families.error}
      notice={notice}
    >
      <form onSubmit={save}>
        <Fieldset legend={t('concerts.new')}>
          <Stack>
            <Group align="flex-end">
              <TextInput required type="date" label={t('concerts.date')} {...field('date')} />
              <TextInput required type="time" label={t('timetable.start')} {...field('start')} />
              <TextInput required type="time" label={t('concerts.end')} {...field('end')} />
              <NativeSelect
                required
                label={t('concerts.hall')}
                data={[
                  choose,
                  ...(buildings.data ?? []).flatMap((b) =>
                    b.rooms.map((r) => ({ value: String(r.id), label: `${b.name}, ${r.name}` })),
                  ),
                ]}
                {...field('room_id')}
              />
            </Group>
            <Title order={4}>{t('concerts.program')}</Title>
            {program.map((_, index) => (
              <Group key={index} align="flex-end">
                <NativeSelect
                  required
                  label={t('concerts.student')}
                  data={[
                    choose,
                    ...(families.data ?? []).flatMap((family) =>
                      family.students.map((s) => ({ value: String(s.id), label: s.name })),
                    ),
                  ]}
                  {...item(index, 'student_id')}
                />
                <TextInput required label={t('concerts.piece')} {...item(index, 'piece')} />
                <NativeSelect
                  required
                  label={t('timetable.teacher')}
                  data={[
                    choose,
                    ...(teachers.data ?? []).map((one) => ({ value: one.id, label: one.name })),
                  ]}
                  {...item(index, 'teacher_id')}
                />
                {program.length > 1 && (
                  <Button
                    variant="subtle"
                    onClick={() => setProgram((rows) => rows.filter((_, i) => i !== index))}
                  >
                    {t('remove')}
                  </Button>
                )}
              </Group>
            ))}
            <Group>
              <Button variant="default" onClick={() => setProgram((rows) => [...rows, EMPTY])}>
                {t('concerts.addPiece')}
              </Button>
              <Button type="submit">{t('save')}</Button>
            </Group>
          </Stack>
        </Fieldset>
      </form>
      {data?.length === 0 && <Text>{t('concerts.none')}</Text>}
      {data?.map((concert) => (
        <Stack key={concert.id} gap="xs">
          <Title order={3}>
            {written(concert.date)} {concert.start}–{concert.end}, {concert.building}, {concert.room}
          </Title>
          <Table>
            <Table.Tbody>
              {concert.program.map((row, index) => (
                <Table.Tr key={index}>
                  <Table.Td>{row.student}</Table.Td>
                  <Table.Td>{row.piece}</Table.Td>
                  <Table.Td>{row.teacher}</Table.Td>
                  <Table.Td>{t(row.photo ? 'families.photoYes' : 'families.photoNo')}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Stack>
      ))}
    </Page>
  )
}
