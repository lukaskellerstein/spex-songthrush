// The office sends term invoices, sees and cancels invoices, and sets what is on them.
import { Anchor, Button, Group, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT, type Key } from '../i18n'
import { useData, type Run } from '../useData'
import { Page } from './Page'

export interface Invoice {
  id: number
  number: string
  family: string
  kind: 'term' | 'further'
  state: 'sent' | 'paid' | 'cancelled'
  owed: number
  issued_on: string
  due_on: string
  total: number
}

interface Term {
  year: number
  term: number
  starts_on: string
  can_send_from: string
  sent_on: string | null
}

const FIELDS = ['name', 'address', 'company_number', 'bank_account'] as const
type Details = Record<(typeof FIELDS)[number], string>

const czech = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString('cs-CZ')

export function Invoices() {
  const t = useT()
  const terms = useData<Term[]>('/api/school/term-invoices')
  const list = useData<Invoice[]>('/api/billing/invoices')
  const waiting = useData<{ year: number; item: string; families: number }[]>(
    '/api/billing/waiting-for-price',
  )

  function send(term: Term) {
    if (!window.confirm(t('invoices.confirmSend'))) return
    const body = { year: term.year, term: term.term }
    void terms.run(() => api('/api/school/term-invoices', body), 'invoices.sending')
  }

  function cancel(invoice: Invoice) {
    if (!window.confirm(t('invoices.confirmCancel'))) return
    void list.run(() =>
      api(`/api/billing/invoices/${invoice.id}/cancel`, undefined, 'POST'),
    )
  }

  return (
    <Page title="nav.invoices" error={terms.error ?? list.error} notice={terms.notice ?? list.notice}>
      {terms.data?.map((term) => (
        <Group key={`${term.year}-${term.term}`}>
          <Text>
            {term.year}/{(term.year + 1) % 100} · {t('timetable.term')} {term.term} (
            {czech(term.starts_on)})
          </Text>
          <Button onClick={() => send(term)}>{t('invoices.send')}</Button>
          <Text size="sm">
            {term.sent_on
              ? `${t('invoices.sentOn')} ${czech(term.sent_on)}`
              : `${t('invoices.from')} ${czech(term.can_send_from)}`}
          </Text>
        </Group>
      ))}
      {waiting.data?.map((row) => (
        <Text key={`${row.year}-${row.item}`} c="red">
          {t('invoices.noPrice')}: {row.year}/{(row.year + 1) % 100},{' '}
          {t(`price.${row.item}` as Key)} ({row.families})
        </Text>
      ))}
      <Button variant="subtle" w={200} onClick={() => void list.run(async () => {}, 'invoices.loaded')}>
        {t('invoices.reload')}
      </Button>
      <Table>
        <Table.Tbody>
          {list.data?.map((invoice) => (
            <Table.Tr key={invoice.id}>
              <Table.Td>
                <Anchor href={`/api/billing/invoices/${invoice.id}/pdf?lang=cs`}>
                  {invoice.number}
                </Anchor>
              </Table.Td>
              <Table.Td>{invoice.family}</Table.Td>
              <Table.Td>{invoice.total} Kč</Table.Td>
              <Table.Td>
                {t('invoices.due')} {czech(invoice.due_on)}
              </Table.Td>
              <Table.Td>
                {invoice.state === 'cancelled' ? (
                  t('invoices.cancelled')
                ) : invoice.state === 'paid' ? (
                  t('invoices.paid')
                ) : (
                  <Button variant="subtle" color="red" onClick={() => cancel(invoice)}>
                    {t('invoices.cancel')}
                  </Button>
                )}
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      <Setup />
    </Page>
  )
}

function Setup() {
  const t = useT()
  const details = useData<Details>('/api/billing/details')
  const year = new Date().getFullYear()
  const numbering = useData<{ first: number }>(`/api/billing/numbering/${year}`)

  return (
    <Stack w={360}>
      <Title order={3}>{t('invoices.setup')}</Title>
      {[details.error, numbering.error].map(
        (error, index) => error && <Text key={index} c="red">{t(error)}</Text>,
      )}
      {(details.notice || numbering.notice) && <Text c="green">{t('saved')}</Text>}
      {numbering.data && (
        <NumberForm year={year} saved={numbering.data.first} run={numbering.run} />
      )}
      {details.data && <DetailsForm saved={details.data} run={details.run} />}
    </Stack>
  )
}

function NumberForm({ year, saved, run }: { year: number; saved: number; run: Run }) {
  const t = useT()
  const [first, setFirst] = useState(String(saved))

  function save(event: FormEvent) {
    event.preventDefault()
    void run(() => api('/api/billing/numbering', { year, first: Number(first) }, 'PUT'))
  }

  return (
    <form onSubmit={save}>
      <Group align="flex-end">
        <TextInput
          type="number"
          min={1}
          label={`${t('invoices.nextNumber')} ${year}`}
          value={first}
          onChange={(event) => setFirst(event.currentTarget.value)}
        />
        <Button type="submit">{t('save')}</Button>
      </Group>
    </form>
  )
}

function DetailsForm({ saved, run }: { saved: Details; run: Run }) {
  const t = useT()
  const [form, setForm] = useState(saved)

  function save(event: FormEvent) {
    event.preventDefault()
    void run(() => api('/api/billing/details', form, 'PUT'))
  }

  return (
    <form onSubmit={save}>
      <Stack>
        {FIELDS.map((field) => (
          <TextInput
            key={field}
            required
            label={t(`invoices.${field}`)}
            value={form[field]}
            onChange={(event) => {
              const value = event.currentTarget.value
              setForm((current) => ({ ...current, [field]: value }))
            }}
          />
        ))}
        <Button type="submit">{t('save')}</Button>
      </Stack>
    </form>
  )
}
