// A parent confirms or declines the places for the next term.
import { Button, Group, Stack, Text } from '@mantine/core'
import { api } from '../api'
import { useLanguage, useT, type Key } from '../i18n'
import { useData } from '../useData'
import { Page } from './Page'

interface MyPlace {
  id: number
  student: string
  course: string
  weekday: number
  start: string
  end: string
  teacher: string
  building: string
  room: string
  last_date: string
  answer: 'confirmed' | 'declined' | null
}

export function MyConfirmations() {
  const t = useT()
  const locale = useLanguage() === 'cs' ? 'cs-CZ' : 'en-GB'
  const { data, error, notice, run } = useData<MyPlace[]>('/api/school/my/confirmations')

  const answer = (id: number, what: 'confirm' | 'decline') =>
    run(() => api(`/api/school/my/confirmations/${id}/${what}`, undefined, 'POST'))

  return (
    <Page title="nav.confirmations" error={error} notice={notice}>
      {data?.length === 0 && <Text>{t('confirmations.none')}</Text>}
      {data?.map((place) => (
        <Stack key={place.id} gap={4}>
          <Text fw={700}>
            {place.student} · {place.course}
          </Text>
          <Text>
            {t(`weekday.${place.weekday}` as Key)} {place.start}–{place.end} · {place.teacher} ·{' '}
            {place.building}, {place.room}
          </Text>
          {place.answer ? (
            <Text>{t(`confirmation.${place.answer}`)}</Text>
          ) : (
            <>
              <Text>
                {t('confirmation.lastDate')}{' '}
                {new Date(`${place.last_date}T00:00:00`).toLocaleDateString(locale)}
              </Text>
              <Group>
                <Button onClick={() => answer(place.id, 'confirm')}>
                  {t('confirmations.confirm')}
                </Button>
                <Button
                  variant="subtle"
                  color="red"
                  onClick={() => {
                    if (window.confirm(t('confirmations.confirmDecline')))
                      void answer(place.id, 'decline')
                  }}
                >
                  {t('offers.decline')}
                </Button>
              </Group>
            </>
          )}
        </Stack>
      ))}
    </Page>
  )
}
