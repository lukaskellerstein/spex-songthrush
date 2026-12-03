// The office opens confirmation for the next term and sees who answered.
import { Button, Group, Table, Text, TextInput } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT, type Key } from '../i18n'
import { useData } from '../useData'
import { Page } from './Page'

interface Overview {
  next: { year: number; term: number; starts_on: string } | null
  round: {
    year: number
    term: number
    last_date: string
    open: boolean
    places: {
      student: string
      family: string
      course: string
      weekday: number
      start: string
      teacher: string
      answer: 'confirmed' | 'declined' | 'released' | null
      first_waiting: string | null
    }[]
  } | null
}

const czech = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString('cs-CZ')

export function NextTerm() {
  const t = useT()
  const { data, error, notice, run } = useData<Overview>('/api/school/confirmation')
  const [last, setLast] = useState('')
  const term = (year: number, number: number) =>
    `${year}/${(year + 1) % 100} · ${t('timetable.term')} ${number}`

  function open(event: FormEvent) {
    event.preventDefault()
    void run(() => api('/api/school/confirmation', { last_date: last }))
  }

  const round = data?.round
  return (
    <Page title="nav.confirmation" error={error} notice={notice}>
      {data?.next && (
        <form onSubmit={open}>
          <Group align="flex-end">
            <Text>
              {term(data.next.year, data.next.term)} ({czech(data.next.starts_on)})
            </Text>
            <TextInput
              required
              type="date"
              label={t('confirmation.lastDate')}
              value={last}
              onChange={(event) => setLast(event.currentTarget.value)}
            />
            <Button type="submit">{t('confirmation.open')}</Button>
          </Group>
        </form>
      )}
      {round && (
        <>
          <Text fw={700}>
            {term(round.year, round.term)} · {t('confirmation.lastDate')} {czech(round.last_date)}
          </Text>
          <Table>
            <Table.Tbody>
              {round.places.map((place, index) => (
                <Table.Tr key={index}>
                  <Table.Td>{place.student}</Table.Td>
                  <Table.Td>{place.family}</Table.Td>
                  <Table.Td>
                    {place.course} · {t(`weekday.${place.weekday}` as Key)} {place.start} ·{' '}
                    {place.teacher}
                  </Table.Td>
                  <Table.Td>{t(`confirmation.${place.answer ?? 'unanswered'}`)}</Table.Td>
                  <Table.Td>
                    {place.first_waiting &&
                      `${t('applications.first')}: ${place.first_waiting}`}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </>
      )}
    </Page>
  )
}
