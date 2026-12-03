// The office cancels a teacher's days, and moves cancelled group lessons.
import { Button, Fieldset, Group, NativeSelect, Text, TextInput, Title } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import { useData, type Run } from '../useData'
import type { Building } from './HoursForm'
import { Page } from './Page'
import type { Teacher } from './Teachers'

interface CancelledLesson {
  id: number
  date: string
  start: string
  end: string
  course: string
  building: string
  room: string
  teacher: string
  room_id: number
}

type Rooms = (Building & { rooms: { id: number; name: string }[] })[]

const written = (value: string) => new Date(`${value}T12:00:00`).toLocaleDateString('cs-CZ')

export function Cancellations() {
  const t = useT()
  const teachers = useData<Teacher[]>('/api/school/teachers')
  const buildings = useData<Rooms>('/api/school/buildings')
  const { data, error, notice, run } = useData<CancelledLesson[]>('/api/school/cancelled-lessons')
  const [form, setForm] = useState({ teacher_id: '', first: '', last: '' })
  const [count, setCount] = useState<number>()

  const field = (name: keyof typeof form) => ({
    value: form[name],
    onChange: (event: { currentTarget: { value: string } }) => {
      const value = event.currentTarget.value
      setForm((current) => ({ ...current, [name]: value }))
    },
  })

  async function cancel(event: FormEvent) {
    event.preventDefault()
    if (!window.confirm(t('cancel.confirm'))) return
    setCount(undefined)
    await run(async () => {
      const body = { ...form, last: form.last || form.first }
      const done = await api<{ lessons: number }>('/api/school/cancellations', body)
      setCount(done.lessons)
    })
  }

  return (
    <Page title="nav.cancellations" error={error ?? teachers.error ?? buildings.error} notice={notice}>
      <form onSubmit={cancel}>
        <Fieldset legend={t('cancel.days')}>
          <Group align="flex-end">
            <NativeSelect
              required
              label={t('timetable.teacher')}
              data={[
                { value: '', label: t('timetable.choose') },
                ...(teachers.data ?? []).map((one) => ({ value: one.id, label: one.name })),
              ]}
              {...field('teacher_id')}
            />
            <TextInput required type="date" label={t('years.from')} {...field('first')} />
            <TextInput type="date" label={t('years.to')} {...field('last')} />
            <Button type="submit" color="red">
              {t('cancel.send')}
            </Button>
          </Group>
        </Fieldset>
      </form>
      {count !== undefined && (
        <Text>
          {t('cancel.done')} {count}
        </Text>
      )}
      <Title order={3}>{t('cancel.groups')}</Title>
      {data?.length === 0 && <Text>{t('timetable.none')}</Text>}
      {data?.map((lesson) => (
        <MoveForm key={lesson.id} lesson={lesson} rooms={buildings.data ?? []} run={run} />
      ))}
    </Page>
  )
}

function MoveForm({ lesson, rooms, run }: { lesson: CancelledLesson; rooms: Rooms; run: Run }) {
  const t = useT()
  const [date, setDate] = useState('')
  const [start, setStart] = useState(lesson.start)
  const [room, setRoom] = useState(String(lesson.room_id))

  async function save(event: FormEvent) {
    event.preventDefault()
    const body = { date, start, room_id: Number(room) }
    await run(() => api(`/api/school/lessons/${lesson.id}/move`, body))
  }

  return (
    <form onSubmit={save}>
      <Fieldset
        legend={`${written(lesson.date)} ${lesson.start}–${lesson.end}, ${lesson.course}, ${lesson.teacher}`}
      >
        <Group align="flex-end">
          <TextInput
            required
            type="date"
            label={t('cancel.newDate')}
            value={date}
            onChange={(event) => setDate(event.currentTarget.value)}
          />
          <TextInput
            required
            type="time"
            label={t('timetable.start')}
            value={start}
            onChange={(event) => setStart(event.currentTarget.value)}
          />
          <NativeSelect
            label={t('rooms.name')}
            value={room}
            data={rooms.flatMap((b) =>
              b.rooms.map((r) => ({ value: String(r.id), label: `${b.name}, ${r.name}` })),
            )}
            onChange={(event) => setRoom(event.currentTarget.value)}
          />
          <Button type="submit">{t('cancel.move')}</Button>
        </Group>
      </Fieldset>
    </form>
  )
}
