import { Button, Group, NativeSelect, Text, TextInput, Title } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import { useData, type Run } from '../useData'
import { Page } from './Page'

type Needs = 'none' | 'piano' | 'drums'

interface Instrument {
  id: number
  name: string
  needs: Needs
}

type Kind = 'theory' | 'songbirds' | 'ensemble'

interface Course {
  id: number
  name: string
  kind: Kind
  level: number | null
  min_age: number
  max_age: number
  size_limit: number
  length_minutes: number
}

interface All {
  instruments: Instrument[]
  lengths: number[]
  groups: Course[]
}

const NEEDS: Needs[] = ['none', 'piano', 'drums']
const KINDS: Kind[] = ['theory', 'songbirds', 'ensemble']
const NUMBERS = ['level', 'min_age', 'max_age', 'size_limit', 'length_minutes'] as const

export function Courses() {
  const t = useT()
  const { data, error, notice, run } = useData<All>('/api/school/courses')

  return (
    <Page title="nav.courses" error={error} notice={notice}>
      <Title order={3}>{t('courses.individual')}</Title>
      <Text>
        {t('courses.lengths')}: {data?.lengths.join(', ')}
      </Text>
      {data?.instruments.map((instrument) => (
        <InstrumentForm key={instrument.id} instrument={instrument} run={run} />
      ))}
      <Text fw={700}>{t('courses.newInstrument')}</Text>
      <InstrumentForm run={run} />
      <Title order={3}>{t('courses.groups')}</Title>
      {data?.groups.map((course) => <GroupForm key={course.id} course={course} run={run} />)}
      <Text fw={700}>{t('courses.newGroup')}</Text>
      <GroupForm run={run} />
    </Page>
  )
}

function InstrumentForm({ instrument, run }: { instrument?: Instrument; run: Run }) {
  const t = useT()
  const [name, setName] = useState(instrument?.name ?? '')
  const [needs, setNeeds] = useState<Needs>(instrument?.needs ?? 'none')

  async function save(event: FormEvent) {
    event.preventDefault()
    const saved = await run(() =>
      instrument
        ? api(`/api/school/instruments/${instrument.id}`, { name, needs }, 'PUT')
        : api('/api/school/instruments', { name, needs }),
    )
    if (saved && !instrument) setName('')
  }

  return (
    <form onSubmit={save}>
      <Group align="flex-end">
        <TextInput
          required
          label={t('courses.instrument')}
          value={name}
          onChange={(event) => setName(event.currentTarget.value)}
        />
        <NativeSelect
          label={t('courses.needs')}
          value={needs}
          data={NEEDS.map((value) => ({ value, label: t(`needs.${value}`) }))}
          onChange={(event) => setNeeds(event.currentTarget.value as Needs)}
        />
        <Button type="submit" variant="light">
          {t(instrument ? 'save' : 'add')}
        </Button>
      </Group>
    </form>
  )
}

function GroupForm({ course, run }: { course?: Course; run: Run }) {
  const t = useT()
  const text = (value: number | null | undefined) => (value == null ? '' : String(value))
  const start = () => ({
    name: course?.name ?? '',
    kind: course?.kind ?? ('theory' as Kind),
    level: text(course?.level),
    min_age: text(course?.min_age),
    max_age: text(course?.max_age),
    size_limit: text(course?.size_limit),
    length_minutes: text(course?.length_minutes),
  })
  const [form, setForm] = useState(start)

  async function save(event: FormEvent) {
    event.preventDefault()
    const numbers = Object.fromEntries(
      NUMBERS.map((key) => [key, form[key] === '' ? null : Number(form[key])]),
    )
    const body = { name: form.name, kind: form.kind, ...numbers }
    const saved = await run(() =>
      course ? api(`/api/school/groups/${course.id}`, body, 'PUT') : api('/api/school/groups', body),
    )
    if (saved && !course) setForm(start())
  }

  const field = (name: keyof ReturnType<typeof start>) => ({
    value: form[name],
    onChange: (event: { currentTarget: { value: string } }) => {
      const value = event.currentTarget.value
      setForm((current) => ({ ...current, [name]: value }))
    },
  })

  return (
    <form onSubmit={save}>
      <Group align="flex-end">
        <TextInput required label={t('field.name')} {...field('name')} />
        <NativeSelect
          label={t('courses.kind')}
          data={KINDS.map((kind) => ({ value: kind, label: t(`kind.${kind}`) }))}
          {...field('kind')}
        />
        {NUMBERS.map((key) => (
          <TextInput
            key={key}
            type="number"
            w={110}
            required={key !== 'level'}
            label={t(`courses.${key}`)}
            {...field(key)}
          />
        ))}
        <Button type="submit" variant="light">
          {t(course ? 'save' : 'add')}
        </Button>
      </Group>
    </form>
  )
}
