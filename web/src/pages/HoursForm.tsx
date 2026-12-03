import { Button, Group, Stack, Text, TextInput } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { useT, type Key } from '../i18n'

export interface Span {
  building_id: number
  weekday: number
  start: string
  end: string
}

export interface Building {
  id: number
  name: string
  hours: { weekday: number; opens: string; closes: string }[]
}

// One from–to for each day that a building is open.
export function HoursForm(props: {
  buildings: Building[]
  hours: Span[]
  onSave: (hours: Span[]) => void
}) {
  const t = useT()
  const [times, setTimes] = useState<Record<string, { start: string; end: string }>>(() =>
    Object.fromEntries(
      props.hours.map((span) => [`${span.building_id}-${span.weekday}`, span] as const),
    ),
  )

  function save(event: FormEvent) {
    event.preventDefault()
    const hours = props.buildings.flatMap((building) =>
      building.hours.flatMap(({ weekday }) => {
        const { start, end } = times[`${building.id}-${weekday}`] ?? { start: '', end: '' }
        return start || end ? [{ building_id: building.id, weekday, start, end }] : []
      }),
    )
    props.onSave(hours)
  }

  function change(key: string, field: 'start' | 'end', value: string) {
    setTimes((all) => ({ ...all, [key]: { ...(all[key] ?? { start: '', end: '' }), [field]: value } }))
  }

  return (
    <form onSubmit={save}>
      <Stack gap="xs">
        <Text size="sm">{t('teachers.hoursHelp')}</Text>
        {props.buildings.map((building) => (
          <Stack key={building.id} gap="xs">
            <Text fw={700}>{building.name}</Text>
            {building.hours.map(({ weekday, opens, closes }) => {
              const key = `${building.id}-${weekday}`
              const day = t(`weekday.${weekday}` as Key)
              return (
                <Group key={key}>
                  <Text w={80}>{day}</Text>
                  {(['start', 'end'] as const).map((field) => (
                    <TextInput
                      key={field}
                      type="time"
                      min={opens}
                      max={closes}
                      aria-label={`${building.name}, ${day}: ${t(field === 'start' ? 'teachers.from' : 'teachers.to')}`}
                      value={times[key]?.[field] ?? ''}
                      onChange={(event) => change(key, field, event.currentTarget.value)}
                    />
                  ))}
                  <Text c="dimmed">
                    {opens}–{closes}
                  </Text>
                </Group>
              )
            })}
          </Stack>
        ))}
        <Group>
          <Button type="submit">{t('teachers.saveHours')}</Button>
        </Group>
      </Stack>
    </form>
  )
}
