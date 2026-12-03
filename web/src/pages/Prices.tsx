import { Button, NativeSelect, Stack, Text, TextInput } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import { useData } from '../useData'
import { Page } from './Page'

const ITEMS = [
  'individual-30',
  'individual-45',
  'individual-60',
  'theory',
  'songbirds',
  'ensemble',
] as const

type Values = Record<(typeof ITEMS)[number], number | null>

export function Prices() {
  const t = useT()
  const { data: years, error } = useData<{ year: number; label: string }[]>('/api/school/years')
  const [chosen, setChosen] = useState<number>()
  // The newest year, until another one is chosen.
  const year = chosen ?? years?.at(-1)?.year

  return (
    <Page title="nav.prices" error={error}>
      {years?.length === 0 && <Text>{t('prices.noYear')}</Text>}
      {years && year !== undefined && (
        <>
          <NativeSelect
            w={200}
            label={t('prices.year')}
            data={years.map((y) => ({ value: String(y.year), label: y.label }))}
            value={String(year)}
            onChange={(event) => setChosen(Number(event.currentTarget.value))}
          />
          <PriceTable key={year} year={year} />
        </>
      )}
    </Page>
  )
}

function PriceTable({ year }: { year: number }) {
  const t = useT()
  const path = `/api/billing/prices/${year}`
  const { data, error, notice, run } = useData<{ prices: Values }>(path)

  return (
    <Page title="prices.perTerm" error={error} notice={notice}>
      {data && (
        <PriceForm
          saved={data.prices}
          onSave={(prices) => void run(() => api(path, { prices }, 'PUT'))}
          label={t('save')}
        />
      )}
    </Page>
  )
}

function PriceForm(props: {
  saved: Values
  onSave: (prices: Record<string, number>) => void
  label: string
}) {
  const t = useT()
  const [form, setForm] = useState(
    () => Object.fromEntries(ITEMS.map((i) => [i, String(props.saved[i] ?? '')])) as
      Record<string, string>,
  )

  function save(event: FormEvent) {
    event.preventDefault()
    // An empty field changes nothing.
    const filled = Object.entries(form).filter(([, value]) => value !== '')
    props.onSave(Object.fromEntries(filled.map(([item, value]) => [item, Number(value)])))
  }

  return (
    <form onSubmit={save}>
      <Stack w={260}>
        {ITEMS.map((item) => (
          <TextInput
            key={item}
            type="number"
            min={0}
            step={1}
            label={`${t(`price.${item}`)} (Kč)`}
            value={form[item]}
            onChange={(event) => {
              const value = event.currentTarget.value
              setForm((current) => ({ ...current, [item]: value }))
            }}
          />
        ))}
        <Button type="submit">{props.label}</Button>
      </Stack>
    </form>
  )
}
