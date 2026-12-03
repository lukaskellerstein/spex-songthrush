import { Button, Fieldset, Group, Stack, Text, TextInput } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import { useData, type Run } from '../useData'
import { Page } from './Page'

interface Break {
  name: string
  start: string
  end: string
}

interface Year {
  year: number
  label: string
  term1_start: string
  term1_end: string
  term2_start: string
  term2_end: string
  breaks: Break[]
  holidays: { date: string; name: string }[]
  teaching_days: string[]
}

const TERMS = ['term1_start', 'term1_end', 'term2_start', 'term2_end'] as const

const czech = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString('cs-CZ')

export function SchoolYears() {
  const t = useT()
  const { data, error, notice, run } = useData<Year[]>('/api/school/years')

  return (
    <Page title="nav.years" error={error} notice={notice}>
      {data?.map((year) => (
        <Fieldset key={year.year} legend={year.label}>
          <Stack>
            <YearForm year={year} run={run} />
            <Text>
              {t('years.teachingDays')}: {year.teaching_days.length}
            </Text>
            <Text fw={700}>{t('years.holidays')}</Text>
            <ul>
              {year.holidays.map((holiday) => (
                <li key={holiday.date}>
                  {czech(holiday.date)} {holiday.name}
                </li>
              ))}
            </ul>
          </Stack>
        </Fieldset>
      ))}
      <Fieldset legend={t('years.new')}>
        <YearForm run={run} />
      </Fieldset>
    </Page>
  )
}

function YearForm({ year, run }: { year?: Year; run: Run }) {
  const t = useT()
  const empty = { term1_start: '', term1_end: '', term2_start: '', term2_end: '' }
  const [terms, setTerms] = useState(
    year ? (Object.fromEntries(TERMS.map((key) => [key, year[key]])) as typeof empty) : empty,
  )
  const [breaks, setBreaks] = useState<Break[]>(year?.breaks ?? [])

  async function save(event: FormEvent) {
    event.preventDefault()
    const body = { ...terms, breaks }
    const saved = await run(() =>
      year ? api(`/api/school/years/${year.year}`, body, 'PUT') : api('/api/school/years', body),
    )
    if (saved && !year) {
      setTerms(empty)
      setBreaks([])
    }
  }

  function change(index: number, field: keyof Break, value: string) {
    setBreaks((all) => all.map((b, i) => (i === index ? { ...b, [field]: value } : b)))
  }

  return (
    <form onSubmit={save}>
      <Stack gap="xs">
        <Group>
          {TERMS.map((key) => (
            <TextInput
              key={key}
              required
              type="date"
              label={t(`years.${key}`)}
              value={terms[key]}
              onChange={(event) => {
                const value = event.currentTarget.value
                setTerms((current) => ({ ...current, [key]: value }))
              }}
            />
          ))}
        </Group>
        <Text fw={700}>{t('years.breaks')}</Text>
        {breaks.map((pause, index) => (
          <Group key={index} align="flex-end">
            <TextInput
              required
              label={t('field.name')}
              value={pause.name}
              onChange={(event) => change(index, 'name', event.currentTarget.value)}
            />
            <TextInput
              required
              type="date"
              label={t('years.from')}
              value={pause.start}
              onChange={(event) => change(index, 'start', event.currentTarget.value)}
            />
            <TextInput
              required
              type="date"
              label={t('years.to')}
              value={pause.end}
              onChange={(event) => change(index, 'end', event.currentTarget.value)}
            />
            <Button
              variant="subtle"
              color="red"
              onClick={() => setBreaks((all) => all.filter((_, i) => i !== index))}
            >
              {t('remove')}
            </Button>
          </Group>
        ))}
        <Group>
          <Button
            variant="light"
            onClick={() => setBreaks((all) => [...all, { name: '', start: '', end: '' }])}
          >
            {t('years.addBreak')}
          </Button>
          <Button type="submit">{t(year ? 'save' : 'add')}</Button>
        </Group>
      </Stack>
    </form>
  )
}
