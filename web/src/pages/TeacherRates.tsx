// The director sets each teacher's two hourly rates.
import { Button, Group, Text, TextInput } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import { useData } from '../useData'
import { Page } from './Page'

interface Rate {
  teacher_id: string
  individual: number
  group: number
}

export function TeacherRates() {
  const teachers = useData<{ id: string; name: string }[]>('/api/school/teachers')
  const rates = useData<Rate[]>('/api/billing/rates')

  return (
    <Page title="nav.rates" error={teachers.error ?? rates.error} notice={rates.notice}>
      {rates.data &&
        teachers.data?.map((teacher) => (
          <RateForm
            key={teacher.id}
            name={teacher.name}
            saved={rates.data?.find((rate) => rate.teacher_id === teacher.id)}
            onSave={(body) =>
              void rates.run(() => api(`/api/billing/rates/${teacher.id}`, body, 'PUT'))
            }
          />
        ))}
    </Page>
  )
}

function RateForm(props: {
  name: string
  saved?: Rate
  onSave: (body: { individual: number; group: number }) => void
}) {
  const t = useT()
  const [individual, setIndividual] = useState(String(props.saved?.individual ?? ''))
  const [group, setGroup] = useState(String(props.saved?.group ?? ''))

  function save(event: FormEvent) {
    event.preventDefault()
    props.onSave({ individual: Number(individual), group: Number(group) })
  }

  return (
    <form onSubmit={save}>
      <Group align="flex-end">
        <Text w={220}>{props.name}</Text>
        <TextInput
          type="number"
          min={0}
          step={1}
          required
          label={`${t('rates.individual')} (Kč)`}
          value={individual}
          onChange={(event) => setIndividual(event.currentTarget.value)}
        />
        <TextInput
          type="number"
          min={0}
          step={1}
          required
          label={`${t('rates.group')} (Kč)`}
          value={group}
          onChange={(event) => setGroup(event.currentTarget.value)}
        />
        <Button type="submit">{t('save')}</Button>
      </Group>
    </form>
  )
}
