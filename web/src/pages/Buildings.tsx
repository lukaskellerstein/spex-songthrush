import { Button, Checkbox, Fieldset, Group, Stack, Text, TextInput } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT, type Key } from '../i18n'
import { useData, type Run } from '../useData'
import { Page } from './Page'

interface Hours {
  weekday: number
  opens: string
  closes: string
}

interface Room {
  id: number
  name: string
  piano: boolean
  grand_piano: boolean
  drum_room: boolean
  size: number
}

interface Building {
  id: number
  name: string
  hours: Hours[]
  rooms: Room[]
}

const WEEKDAYS = [0, 1, 2, 3, 4, 5, 6]

export function Buildings() {
  const t = useT()
  const { data, error, notice, run } = useData<Building[]>('/api/school/buildings')

  return (
    <Page title="nav.buildings" error={error} notice={notice}>
      {data?.map((building) => (
        <Fieldset key={building.id} legend={building.name}>
          <Stack>
            <BuildingForm building={building} run={run} />
            {building.rooms.map((room) => (
              <RoomForm key={room.id} buildingId={building.id} room={room} run={run} />
            ))}
            <Text fw={700}>{t('rooms.new')}</Text>
            <RoomForm buildingId={building.id} run={run} />
          </Stack>
        </Fieldset>
      ))}
      <Fieldset legend={t('buildings.new')}>
        <BuildingForm run={run} />
      </Fieldset>
    </Page>
  )
}

function BuildingForm({ building, run }: { building?: Building; run: Run }) {
  const t = useT()
  const week = () =>
    WEEKDAYS.map((weekday) => {
      const hours = building?.hours.find((h) => h.weekday === weekday)
      return { opens: hours?.opens ?? '', closes: hours?.closes ?? '' }
    })
  const [name, setName] = useState(building?.name ?? '')
  const [days, setDays] = useState(week)

  async function save(event: FormEvent) {
    event.preventDefault()
    // A day with both times empty is closed.
    const hours = days
      .map((day, weekday) => ({ weekday, ...day }))
      .filter((day) => day.opens || day.closes)
    const body = { name, hours }
    const saved = await run(() =>
      building
        ? api(`/api/school/buildings/${building.id}`, body, 'PUT')
        : api('/api/school/buildings', body),
    )
    if (saved && !building) {
      setName('')
      setDays(week())
    }
  }

  function change(weekday: number, field: 'opens' | 'closes', value: string) {
    setDays((all) => all.map((day, i) => (i === weekday ? { ...day, [field]: value } : day)))
  }

  return (
    <form onSubmit={save}>
      <Stack gap="xs">
        <TextInput
          required
          label={t('field.name')}
          value={name}
          onChange={(event) => setName(event.currentTarget.value)}
        />
        <Text size="sm">{t('buildings.hoursHelp')}</Text>
        {WEEKDAYS.map((weekday) => {
          const day = t(`weekday.${weekday}` as Key)
          return (
            <Group key={weekday}>
              <Text w={80}>{day}</Text>
              {(['opens', 'closes'] as const).map((field) => (
                <TextInput
                  key={field}
                  type="time"
                  aria-label={`${day}: ${t(`buildings.${field}`)}`}
                  value={days[weekday][field]}
                  onChange={(event) => change(weekday, field, event.currentTarget.value)}
                />
              ))}
            </Group>
          )
        })}
        <Group>
          <Button type="submit">{t(building ? 'save' : 'add')}</Button>
        </Group>
      </Stack>
    </form>
  )
}

function RoomForm({ buildingId, room, run }: { buildingId: number; room?: Room; run: Run }) {
  const t = useT()
  const empty = { name: '', piano: false, grand_piano: false, drum_room: false, size: '' }
  const [form, setForm] = useState(room ? { ...room, size: String(room.size) } : empty)

  async function save(event: FormEvent) {
    event.preventDefault()
    const body = { ...form, size: Number(form.size) }
    const saved = await run(() =>
      room
        ? api(`/api/school/rooms/${room.id}`, body, 'PUT')
        : api(`/api/school/buildings/${buildingId}/rooms`, body),
    )
    if (saved && !room) setForm(empty)
  }

  const flag = (name: 'piano' | 'grand_piano' | 'drum_room', label: Key) => (
    <Checkbox
      label={t(label)}
      checked={form[name]}
      onChange={(event) => {
        const checked = event.currentTarget.checked
        setForm((current) => ({ ...current, [name]: checked }))
      }}
    />
  )
  const field = (name: 'name' | 'size') => ({
    required: true,
    value: form[name],
    onChange: (event: { currentTarget: { value: string } }) => {
      const value = event.currentTarget.value
      setForm((current) => ({ ...current, [name]: value }))
    },
  })

  return (
    <form onSubmit={save}>
      <Group align="flex-end">
        <TextInput label={t('rooms.name')} {...field('name')} />
        <TextInput type="number" min={1} w={100} label={t('rooms.size')} {...field('size')} />
        {flag('piano', 'rooms.piano')}
        {flag('grand_piano', 'rooms.grandPiano')}
        {flag('drum_room', 'rooms.drumRoom')}
        <Button type="submit" variant="light">
          {t(room ? 'save' : 'add')}
        </Button>
      </Group>
    </form>
  )
}
