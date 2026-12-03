// The office keeps the instruments to rent, rents them out and takes them back.
import { Button, Group, NativeSelect, Stack, Text, TextInput, Title } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT, type Key } from '../i18n'
import { useData } from '../useData'
import type { Family } from './Families'
import { Page } from './Page'

const CONDITIONS = ['good', 'damaged', 'in_repair'] as const
type Condition = (typeof CONDITIONS)[number]

interface RentalInstrument {
  id: number
  number: string
  instrument_id: number
  kind: string
  size: string
  condition: Condition
  rented_to: string | null
}

interface Rental {
  id: number
  number: string
  kind: string
  student: string
  year: number
  term: number
  returned_on: string | null
}

interface Term {
  year: number
  term: number
}

type Change = (action: () => Promise<unknown>) => Promise<boolean>

const years = (term: Term) => `${term.year}/${(term.year + 1) % 100}`

export function Rentals() {
  const t = useT()
  const instruments = useData<RentalInstrument[]>('/api/school/rental-instruments')
  const rentals = useData<Rental[]>('/api/school/rentals')
  const [open, setOpen] = useState<number | 'new'>()

  // Renting and returning change both lists.
  const change: Change = async (action) => {
    const done = await rentals.run(action)
    if (done) await instruments.run(async () => {})
    return done
  }

  return (
    <Page
      title="nav.rentals"
      error={instruments.error ?? rentals.error}
      notice={instruments.notice ?? rentals.notice}
    >
      <Group>
        <Button onClick={() => setOpen('new')}>{t('rentals.newInstrument')}</Button>
      </Group>
      {open === 'new' && <InstrumentForm change={instruments.run} onSaved={() => setOpen(undefined)} />}
      {instruments.data?.map((instrument) => (
        <Stack key={instrument.id} gap="xs">
          <Group>
            <Text fw={700}>{instrument.number}</Text>
            <Text>
              {instrument.kind} {instrument.size} · {t(`condition.${instrument.condition}` as Key)}
              {instrument.rented_to && ` · ${t('rentals.rentedTo')} ${instrument.rented_to}`}
            </Text>
            <Button variant="subtle" onClick={() => setOpen(instrument.id)}>
              {t('edit')}
            </Button>
          </Group>
          {open === instrument.id && (
            <InstrumentForm instrument={instrument} change={instruments.run} onSaved={() => setOpen(undefined)} />
          )}
        </Stack>
      ))}

      <Title order={3}>{t('rentals.new')}</Title>
      <RentForm instruments={instruments.data ?? []} change={change} />

      <Title order={3}>{t('rentals.out')}</Title>
      {rentals.data
        ?.filter((rental) => !rental.returned_on)
        .map((rental) => <Out key={rental.id} rental={rental} change={change} />)}
    </Page>
  )
}

function InstrumentForm(props: { instrument?: RentalInstrument; change: Change; onSaved: () => void }) {
  const { instrument, change, onSaved } = props
  const t = useT()
  const courses = useData<{ instruments: { id: number; name: string }[] }>('/api/school/courses')
  const [number, setNumber] = useState(instrument?.number ?? '')
  const [kind, setKind] = useState(String(instrument?.instrument_id ?? ''))
  const [size, setSize] = useState(instrument?.size ?? '')
  const [condition, setCondition] = useState<string>(instrument?.condition ?? 'good')

  async function save(event: FormEvent) {
    event.preventDefault()
    const body = { number, instrument_id: Number(kind), size, condition }
    const url = '/api/school/rental-instruments'
    const saved = await change(() =>
      instrument ? api(`${url}/${instrument.id}`, body, 'PUT') : api(url, body),
    )
    if (saved) onSaved()
  }

  return (
    <form onSubmit={save}>
      <Group align="flex-end">
        <TextInput required label={t('rentals.number')} value={number} onChange={(e) => setNumber(e.currentTarget.value)} />
        <NativeSelect
          required
          label={t('rentals.kind')}
          value={kind}
          onChange={(e) => setKind(e.currentTarget.value)}
          data={[
            { value: '', label: t('timetable.choose') },
            ...(courses.data?.instruments ?? []).map((i) => ({ value: String(i.id), label: i.name })),
          ]}
        />
        <TextInput label={t('rentals.size')} value={size} onChange={(e) => setSize(e.currentTarget.value)} />
        <NativeSelect
          label={t('rentals.condition')}
          value={condition}
          onChange={(e) => setCondition(e.currentTarget.value)}
          data={CONDITIONS.map((c) => ({ value: c, label: t(`condition.${c}` as Key) }))}
        />
        <Button type="submit">{t(instrument ? 'save' : 'add')}</Button>
      </Group>
    </form>
  )
}

function RentForm({ instruments, change }: { instruments: RentalInstrument[]; change: Change }) {
  const t = useT()
  const families = useData<Family[]>('/api/school/families')
  const terms = useData<Term[]>('/api/school/term-invoices') // the terms that are not over
  const [instrument, setInstrument] = useState('')
  const [student, setStudent] = useState('')
  const [term, setTerm] = useState('')

  function save(event: FormEvent) {
    event.preventDefault()
    const chosen = terms.data?.[Number(term || 0)]
    if (!chosen) return
    void change(() =>
      api('/api/school/rentals', {
        rental_instrument_id: Number(instrument),
        student_id: Number(student),
        year: chosen.year,
        term: chosen.term,
      }),
    )
  }

  const choose = { value: '', label: t('timetable.choose') }
  return (
    <form onSubmit={save}>
      <Group align="flex-end">
        <NativeSelect
          required
          label={t('rentals.instrument')}
          value={instrument}
          onChange={(e) => setInstrument(e.currentTarget.value)}
          data={[
            choose,
            ...instruments
              .filter((i) => !i.rented_to && i.condition !== 'in_repair')
              .map((i) => ({ value: String(i.id), label: `${i.number} ${i.kind} ${i.size}` })),
          ]}
        />
        <NativeSelect
          required
          label={t('rentals.student')}
          value={student}
          onChange={(e) => setStudent(e.currentTarget.value)}
          data={[
            choose,
            ...(families.data ?? []).flatMap((f) =>
              f.students.map((s) => ({ value: String(s.id), label: `${s.name} (${f.name})` })),
            ),
          ]}
        />
        <NativeSelect
          label={t('timetable.term')}
          value={term}
          onChange={(e) => setTerm(e.currentTarget.value)}
          data={(terms.data ?? []).map((row, index) => ({
            value: String(index),
            label: `${years(row)} · ${row.term}`,
          }))}
        />
        <Button type="submit">{t('rentals.rent')}</Button>
      </Group>
    </form>
  )
}

function Out({ rental, change }: { rental: Rental; change: Change }) {
  const t = useT()
  const [condition, setCondition] = useState<string>('good')
  const [keep, setKeep] = useState('')
  const [reason, setReason] = useState('')
  const good = condition === 'good'

  function save(event: FormEvent) {
    event.preventDefault()
    const body = good ? { condition } : { condition, keep: Number(keep), reason }
    void change(() => api(`/api/school/rentals/${rental.id}/return`, body))
  }

  return (
    <form onSubmit={save}>
      <Group align="flex-end">
        <Text w={320}>
          {rental.number} {rental.kind} · {rental.student} · {years(rental)} · {rental.term}
        </Text>
        <NativeSelect
          label={t('rentals.condition')}
          value={condition}
          onChange={(e) => setCondition(e.currentTarget.value)}
          data={CONDITIONS.map((c) => ({ value: c, label: t(`condition.${c}` as Key) }))}
        />
        {!good && (
          <>
            <TextInput required type="number" min={0} max={2000} label={t('rentals.keep')} value={keep} onChange={(e) => setKeep(e.currentTarget.value)} />
            <TextInput required label={t('rentals.reason')} value={reason} onChange={(e) => setReason(e.currentTarget.value)} />
          </>
        )}
        <Button type="submit">{t('rentals.return')}</Button>
      </Group>
    </form>
  )
}
