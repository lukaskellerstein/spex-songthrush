// The concerts in which a parent's children play, in the language the parent chose.
import { Stack, Text, Title } from '@mantine/core'
import { useLanguage, useT } from '../i18n'
import { useData } from '../useData'
import { Page } from './Page'

interface Concert {
  id: number
  date: string
  start: string
  end: string
  building: string
  room: string
  program: { student: string; piece: string; teacher: string }[]
}

export function MyConcerts() {
  const t = useT()
  const locale = useLanguage() === 'cs' ? 'cs-CZ' : 'en-GB'
  const { data, error } = useData<Concert[]>('/api/school/my/concerts')
  const day = (value: string) =>
    new Date(`${value}T12:00:00`).toLocaleDateString(locale, {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    })

  return (
    <Page title="nav.concerts" error={error}>
      {data?.length === 0 && <Text>{t('concerts.none')}</Text>}
      {data?.map((concert) => (
        <Stack key={concert.id} gap={4}>
          <Title order={3}>{day(concert.date)}</Title>
          <Text>
            {concert.start}–{concert.end}, {concert.building}, {concert.room}
          </Text>
          {concert.program.map((row, index) => (
            <Text key={index}>
              {row.student}: {row.piece} ({row.teacher})
            </Text>
          ))}
        </Stack>
      ))}
    </Page>
  )
}
