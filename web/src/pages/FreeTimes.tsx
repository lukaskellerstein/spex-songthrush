// A teacher offers free times for make-up lessons and sees which are booked.
import { Button, Group, NativeSelect, Table, Text, TextInput, Title } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import { useData } from '../useData'
import { Page } from './Page'

interface Time {
  id: number
  date: string
  start: string
  end: string
  building: string
  room: string
}

interface Times {
  free: Time[]
  booked: (Time & { course: string; student: string })[]
  rooms: { id: number; building: string; room: string }[]
  lengths: number[]
}

const day = (value: string) => new Date(`${value}T12:00:00`).toLocaleDateString('cs-CZ')

export function FreeTimes() {
  const t = useT()
  const { data, error, notice, run } = useData<Times>('/api/school/my/free-times')
  const [form, setForm] = useState({ date: '', start: '', length: '45', room: '' })
  const change = (values: Partial<typeof form>) => setForm((all) => ({ ...all, ...values }))

  async function offer(event: FormEvent) {
    event.preventDefault()
    await run(() =>
      api('/api/school/my/free-times', {
        date: form.date,
        start: form.start,
        length_minutes: Number(form.length),
        room_id: Number(form.room),
      }),
    )
  }

  return (
    <Page title="nav.freeTimes" error={error} notice={notice}>
      <form onSubmit={offer}>
        <Group align="flex-end">
          <TextInput
            type="date"
            required
            label={t('applications.date')}
            value={form.date}
            onChange={(event) => change({ date: event.currentTarget.value })}
          />
          <TextInput
            type="time"
            required
            label={t('timetable.start')}
            value={form.start}
            onChange={(event) => change({ start: event.currentTarget.value })}
          />
          <NativeSelect
            label={t('courses.lengths')}
            value={form.length}
            data={(data?.lengths ?? []).map(String)}
            onChange={(event) => change({ length: event.currentTarget.value })}
          />
          <NativeSelect
            required
            label={t('makeups.room')}
            value={form.room}
            data={[
              { value: '', label: t('timetable.choose') },
              ...(data?.rooms ?? []).map((r) => ({
                value: String(r.id),
                label: `${r.building}, ${r.room}`,
              })),
            ]}
            onChange={(event) => change({ room: event.currentTarget.value })}
          />
          <Button type="submit">{t('add')}</Button>
        </Group>
      </form>
      <Title order={3}>{t('makeups.free')}</Title>
      {data?.free.length === 0 && <Text>{t('timetable.none')}</Text>}
      <Table>
        <Table.Tbody>
          {data?.free.map((time) => (
            <Table.Tr key={time.id}>
              <Table.Td>{day(time.date)}</Table.Td>
              <Table.Td>
                {time.start}–{time.end}
              </Table.Td>
              <Table.Td>
                {time.building}, {time.room}
              </Table.Td>
              <Table.Td>
                <Button
                  variant="subtle"
                  onClick={() =>
                    run(() => api(`/api/school/my/free-times/${time.id}`, undefined, 'DELETE'))
                  }
                >
                  {t('remove')}
                </Button>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      <Title order={3}>{t('makeups.booked')}</Title>
      {data?.booked.length === 0 && <Text>{t('timetable.none')}</Text>}
      {data?.booked.map((time) => (
        <Text key={time.id}>
          {day(time.date)} {time.start}–{time.end}, {time.student}, {time.course}, {time.building},{' '}
          {time.room}
        </Text>
      ))}
    </Page>
  )
}
