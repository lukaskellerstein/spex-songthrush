// The office closes a month and downloads its file for the accountant.
import { Anchor, Button, Group, Text, TextInput } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import { useData } from '../useData'
import { Page } from './Page'

interface Month {
  year: number
  month: number
}

const label = (m: Month) => `${m.month}/${m.year}`

export function TeachersPay() {
  const t = useT()
  const closed = useData<Month[]>('/api/school/months')
  // The pay of a month arrives in billing a moment after it is closed.
  const pay = useData<(Month & { missing_rates: string[] })[]>('/api/billing/pay')
  const [chosen, setChosen] = useState('')

  async function close(event: FormEvent) {
    event.preventDefault()
    const [year, month] = chosen.split('-').map(Number)
    if (!year || !month || !window.confirm(t('pay.confirmClose'))) return
    const url = `/api/school/months/${year}/${month}/close`
    if (await closed.run(() => api(url, undefined, 'POST'))) {
      await new Promise((done) => setTimeout(done, 2000))
      await pay.run(async () => {})
    }
  }

  return (
    <Page title="nav.pay" error={closed.error ?? pay.error} notice={closed.notice}>
      <form onSubmit={(event) => void close(event)}>
        <Group align="flex-end">
          <TextInput
            type="month"
            required
            label={t('pay.month')}
            value={chosen}
            onChange={(event) => setChosen(event.currentTarget.value)}
          />
          <Button type="submit">{t('pay.close')}</Button>
        </Group>
      </form>
      {closed.data?.map((month) => {
        const ready = pay.data?.find((p) => p.year === month.year && p.month === month.month)
        return (
          <Group key={label(month)}>
            <Text w={100}>{label(month)}</Text>
            {!ready && <Text>{t('pay.preparing')}</Text>}
            {ready && ready.missing_rates.length > 0 && (
              <Text>
                {t('pay.noRate')}: {ready.missing_rates.join(', ')}
              </Text>
            )}
            {ready && ready.missing_rates.length === 0 && (
              <Anchor href={`/api/billing/pay/${month.year}/${month.month}`}>
                {t('pay.download')}
              </Anchor>
            )}
          </Group>
        )
      })}
    </Page>
  )
}
