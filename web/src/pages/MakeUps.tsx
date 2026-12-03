// A parent books make-up lessons for the lessons their children missed.
import { Button, Group, Stack, Text, Title } from '@mantine/core'
import { api } from '../api'
import { useLanguage, useT, type Key } from '../i18n'
import { useData } from '../useData'
import { Page } from './Page'

interface Child {
  student_id: number
  name: string
  rights: {
    lesson_id: number
    date: string
    course: string
    reason: 'cancelled' | 'excused'
    times: {
      id: number
      date: string
      start: string
      end: string
      teacher: string
      building: string
      room: string
    }[]
  }[]
}

export function MakeUps() {
  const t = useT()
  const locale = useLanguage() === 'cs' ? 'cs-CZ' : 'en-GB'
  const { data, error, notice, run } = useData<Child[]>('/api/school/my/makeups')
  const day = (value: string) =>
    new Date(`${value}T12:00:00`).toLocaleDateString(locale, {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    })

  async function book(student: number, lesson: number, time: number) {
    const body = { student_id: student, lesson_id: lesson, free_time_id: time }
    await run(() => api('/api/school/my/makeups', body), 'makeups.done')
  }

  return (
    <Page title="nav.makeups" error={error} notice={notice}>
      {data?.map((child) => (
        <Stack key={child.student_id} gap="xs">
          <Title order={3}>{child.name}</Title>
          {child.rights.length === 0 && <Text>{t('makeups.none')}</Text>}
          {child.rights.map((right) => (
            <Stack key={right.lesson_id} gap="xs">
              <Text fw={700}>
                {right.course}, {day(right.date)} ({t(`makeups.${right.reason}` as Key)})
              </Text>
              {right.times.length === 0 && <Text>{t('makeups.noTimes')}</Text>}
              {right.times.map((time) => (
                <Group key={time.id}>
                  <Text>
                    {day(time.date)} {time.start}–{time.end}, {time.teacher}, {time.building},{' '}
                    {time.room}
                  </Text>
                  <Button
                    variant="light"
                    onClick={() => book(child.student_id, right.lesson_id, time.id)}
                  >
                    {t('makeups.book')}
                  </Button>
                </Group>
              ))}
            </Stack>
          ))}
        </Stack>
      ))}
    </Page>
  )
}
