// The office's applications: waiting lists, trial lessons and offers of a place.
import { Button, Fieldset, Group, NativeSelect, Stack, Text, TextInput, Title } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT, type Key } from '../i18n'
import { useData } from '../useData'
import type { Building } from './HoursForm'
import { Page } from './Page'
import type { Teacher } from './Teachers'

interface Slot {
  weekday: number
  start: string
  teacher_id: string
  room_id: number
}

interface Application {
  id: number
  status: 'waiting' | 'offered' | 'accepted' | 'declined'
  applied_on: string
  instrument_id: number | null
  course: string
  days: number[]
  times: string
  plays: string
  student: { name: string; birth_date: string }
  family: { name: string; email: string; phone: string }
  trial: { date: string; start: string; teacher_id: string; room_id: number } | null
  offer: (Slot & { starts_on: string }) | null
}

interface WaitingList {
  instrument_id: number | null
  group_id: number | null
  course: string
  first: { student: string; applied_on: string }
  applications: { id: number; student: string; applied_on: string }[]
  freed: (Slot & { id: number; term: number })[]
}

interface Lists {
  teachers: Teacher[]
  rooms: { id: number; name: string }[]
  years: { year: number; label: string }[]
  lengths: number[]
}

export function Applications() {
  const t = useT()
  const applications = useData<Application[]>('/api/school/applications')
  const waiting = useData<WaitingList[]>('/api/school/waiting')
  const teachers = useData<Teacher[]>('/api/school/teachers')
  const buildings = useData<(Building & { rooms: { id: number; name: string }[] })[]>(
    '/api/school/buildings',
  )
  const years = useData<Lists['years']>('/api/school/years')
  const courses = useData<{ lengths: number[] }>('/api/school/courses')
  const [open, setOpen] = useState<{ id: number; what: 'trial' | 'offer' }>()

  const lists: Lists = {
    teachers: (teachers.data ?? []).filter((one) => one.active),
    rooms: (buildings.data ?? []).flatMap((b) =>
      b.rooms.map((r) => ({ id: r.id, name: `${b.name}, ${r.name}` })),
    ),
    years: years.data ?? [],
    lengths: courses.data?.lengths ?? [],
  }
  const where = (slot: { teacher_id: string; room_id: number }) =>
    [
      lists.teachers.find((x) => x.id === slot.teacher_id)?.name,
      lists.rooms.find((r) => r.id === slot.room_id)?.name,
    ].join(', ')
  const weekday = (day: number) => t(`weekday.${day}` as Key)

  // Every change can move the waiting lists too.
  async function run(action: () => Promise<unknown>) {
    const done = await applications.run(action)
    await waiting.run(async () => {})
    return done
  }

  const act = (id: number, what: string, body?: unknown) =>
    run(() => api(`/api/school/applications/${id}/${what}`, body, 'POST'))

  return (
    <Page title="nav.applications" error={applications.error ?? waiting.error} notice={applications.notice}>
      <Title order={3}>{t('applications.waiting')}</Title>
      {waiting.data?.map((list) => (
        <Stack key={`${list.instrument_id}-${list.group_id}`} gap={4}>
          <Text fw={700}>{list.course}</Text>
          <Text>
            {t('applications.first')}: {list.first.student}
          </Text>
          {list.freed.map((slot) => (
            <Group key={slot.id}>
              <Text c="green">
                {t('applications.freed')}: {weekday(slot.weekday)} {slot.start}, {where(slot)} →{' '}
                {list.first.student}
              </Text>
              <Button
                variant="subtle"
                onClick={() => run(() => api(`/api/school/waiting/freed/${slot.id}`, undefined, 'DELETE'))}
              >
                {t('applications.dismiss')}
              </Button>
            </Group>
          ))}
          <Text size="sm">
            {list.applications.map((a, i) => `${i + 1}. ${a.student} (${a.applied_on})`).join(' · ')}
          </Text>
        </Stack>
      ))}

      <Title order={3}>{t('applications.all')}</Title>
      {applications.data?.length === 0 && <Text>{t('applications.none')}</Text>}
      {applications.data?.map((one) => (
        <Stack key={one.id} gap={4}>
          <Text fw={700}>
            {one.student.name} · {one.course} · {t(`application.${one.status}` as Key)}
          </Text>
          <Text size="sm">
            {one.applied_on} · {one.student.birth_date} · {one.family.name}, {one.family.email},{' '}
            {one.family.phone}
          </Text>
          <Text size="sm">
            {one.days.map(weekday).join(', ')} {one.times}
            {one.plays && ` · ${one.plays}`}
          </Text>
          {one.trial && (
            <Text size="sm">
              {t('applications.trial')}: {one.trial.date} {one.trial.start}, {where(one.trial)}
            </Text>
          )}
          {one.offer && (
            <Text size="sm">
              {weekday(one.offer.weekday)} {one.offer.start}, {where(one.offer)} ·{' '}
              {t('applications.startsOn')} {one.offer.starts_on}
            </Text>
          )}
          <Group>
            {one.status === 'waiting' && (
              <>
                <Button variant="light" onClick={() => setOpen({ id: one.id, what: 'trial' })}>
                  {t('applications.invite')}
                </Button>
                <Button variant="light" onClick={() => setOpen({ id: one.id, what: 'offer' })}>
                  {t('applications.offer')}
                </Button>
              </>
            )}
            {one.status === 'offered' && (
              <Button variant="subtle" onClick={() => act(one.id, 'withdraw')}>
                {t('applications.withdraw')}
              </Button>
            )}
            {one.status === 'declined' && (
              <Button variant="subtle" onClick={() => act(one.id, 'reopen')}>
                {t('applications.reopen')}
              </Button>
            )}
          </Group>
          {one.status === 'waiting' && open?.id === one.id && (
            <PlaceForm
              key={open.what}
              what={open.what}
              individual={one.instrument_id !== null}
              lists={lists}
              onClose={() => setOpen(undefined)}
              onSend={async (body) => {
                if (await act(one.id, open.what, body)) setOpen(undefined)
              }}
            />
          )}
        </Stack>
      ))}
    </Page>
  )
}

function PlaceForm(props: {
  what: 'trial' | 'offer'
  individual: boolean
  lists: Lists
  onSend: (body: unknown) => void
  onClose: () => void
}) {
  const { what, lists } = props
  const t = useT()
  const [form, setForm] = useState({
    date: '',
    year: '',
    term: '1',
    weekday: '0',
    start: '',
    teacher_id: '',
    room_id: '',
    length: '45',
    starts_on: '',
  })
  const year = form.year || String(lists.years.at(-1)?.year ?? '')
  const field = (name: keyof typeof form) => ({
    value: form[name],
    onChange: (event: { currentTarget: { value: string } }) => {
      const value = event.currentTarget.value
      setForm((current) => ({ ...current, [name]: value }))
    },
  })
  const choose = { value: '', label: t('timetable.choose') }

  function send(event: FormEvent) {
    event.preventDefault()
    const place = { start: form.start, teacher_id: form.teacher_id, room_id: Number(form.room_id) }
    props.onSend(
      what === 'trial'
        ? { ...place, date: form.date }
        : {
            ...place,
            year: Number(year),
            term: Number(form.term),
            weekday: Number(form.weekday),
            length_minutes: props.individual ? Number(form.length) : null,
            starts_on: form.starts_on || null,
          },
    )
  }

  return (
    <form onSubmit={send}>
      <Fieldset legend={t(what === 'trial' ? 'applications.invite' : 'applications.offer')}>
        <Group align="flex-end">
          {what === 'trial' ? (
            <TextInput required type="date" label={t('applications.date')} {...field('date')} />
          ) : (
            <>
              <NativeSelect
                label={t('prices.year')}
                data={lists.years.map((y) => ({ value: String(y.year), label: y.label }))}
                {...field('year')}
                value={year}
              />
              <NativeSelect label={t('timetable.term')} data={['1', '2']} {...field('term')} />
              <NativeSelect
                label={t('timetable.weekday')}
                data={[0, 1, 2, 3, 4, 5, 6].map((d) => ({
                  value: String(d),
                  label: t(`weekday.${d}` as Key),
                }))}
                {...field('weekday')}
              />
              {props.individual && (
                <NativeSelect
                  label={t('courses.length_minutes')}
                  data={lists.lengths.map(String)}
                  {...field('length')}
                />
              )}
              <TextInput type="date" label={t('applications.startsOn')} {...field('starts_on')} />
            </>
          )}
          <TextInput required type="time" label={t('timetable.start')} {...field('start')} />
          <NativeSelect
            required
            label={t('timetable.teacher')}
            data={[choose, ...lists.teachers.map((x) => ({ value: x.id, label: x.name }))]}
            {...field('teacher_id')}
          />
          <NativeSelect
            required
            label={t('rooms.name')}
            data={[choose, ...lists.rooms.map((r) => ({ value: String(r.id), label: r.name }))]}
            {...field('room_id')}
          />
          <Button type="submit">{t('applications.send')}</Button>
          <Button variant="subtle" onClick={props.onClose}>
            {t('timetable.close')}
          </Button>
        </Group>
      </Fieldset>
    </form>
  )
}
