// A parent accepts or declines the offered places.
import { Button, Group, Stack, Text } from '@mantine/core'
import { api } from '../api'
import { useLanguage, useT, type Key } from '../i18n'
import { useData } from '../useData'
import { Page } from './Page'

interface Offer {
  id: number
  student: string
  course: string
  weekday: number
  start: string
  end: string
  teacher: string
  building: string
  room: string
  starts_on: string
}

export function MyOffers() {
  const t = useT()
  const locale = useLanguage() === 'cs' ? 'cs-CZ' : 'en-GB'
  const { data, error, notice, run } = useData<Offer[]>('/api/school/my/offers')

  const answer = (id: number, what: 'accept' | 'decline') =>
    run(
      () => api(`/api/school/my/offers/${id}/${what}`, undefined, 'POST'),
      what === 'accept' ? 'offers.accepted' : 'offers.declined',
    )

  return (
    <Page title="nav.offers" error={error} notice={notice}>
      {data?.length === 0 && <Text>{t('offers.none')}</Text>}
      {data?.map((offer) => (
        <Stack key={offer.id} gap={4}>
          <Text fw={700}>
            {offer.student} · {offer.course}
          </Text>
          <Text>
            {t(`weekday.${offer.weekday}` as Key)} {offer.start}–{offer.end} · {offer.teacher} ·{' '}
            {offer.building}, {offer.room}
          </Text>
          <Text>
            {t('applications.startsOn')} {new Date(offer.starts_on).toLocaleDateString(locale)}
          </Text>
          <Group>
            <Button onClick={() => answer(offer.id, 'accept')}>{t('offers.accept')}</Button>
            <Button
              variant="subtle"
              color="red"
              onClick={() => {
                if (window.confirm(t('offers.confirmDecline'))) void answer(offer.id, 'decline')
              }}
            >
              {t('offers.decline')}
            </Button>
          </Group>
        </Stack>
      ))}
    </Page>
  )
}
