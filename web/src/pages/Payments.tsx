// The office loads the bank file, sorts what did not match, and sees what is owed both ways.
import { Button, FileInput, Group, MultiSelect, Table, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import { useData } from '../useData'
import type { Invoice } from './Invoices'
import { Page } from './Page'

interface Payment {
  id: number
  source: 'bank' | 'card'
  date: string
  amount: number
  currency: string
  variable_symbol: string
  account_name: string
  message: string
}

interface MoneyBack {
  family_id: number
  family: string
  amount: number
  students: string[]
}

interface Deposit {
  rental_id: number
  family: string
  student: string
  instrument: string
  keep: number
  reason: string
  amount: number
  invoice: string | null
  invoice_paid: boolean
}

interface Loaded {
  paid: number
  to_sort: number
  known: number
}

const czech = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString('cs-CZ')

export function Payments() {
  const t = useT()
  const list = useData<Payment[]>('/api/billing/payments')
  const invoices = useData<Invoice[]>('/api/billing/invoices')
  const unpaid = useData<Invoice[]>('/api/billing/unpaid')
  const back = useData<MoneyBack[]>('/api/billing/money-back')
  const deposits = useData<Deposit[]>('/api/billing/deposits')
  const [loaded, setLoaded] = useState<Loaded>()

  const open = (invoices.data ?? [])
    .filter((invoice) => invoice.state === 'sent' && invoice.owed > 0)
    .map((invoice) => ({
      value: String(invoice.id),
      label: `${invoice.number} ${invoice.family} (${invoice.owed} Kč)`,
    }))

  // A change of one list can change the others.
  async function change(action: () => Promise<unknown>) {
    if (await list.run(action)) {
      await Promise.all([invoices, unpaid, back].map((data) => data.run(async () => {})))
    }
  }

  async function load(file: File | null) {
    if (!file) return
    setLoaded(undefined)
    const content = await file.text()
    await change(async () => setLoaded(await api<Loaded>('/api/billing/bank-statements', { content })))
  }

  return (
    <Page
      title="nav.payments"
      error={list.error ?? back.error ?? deposits.error}
      notice={list.notice ?? back.notice ?? deposits.notice}
    >
      <FileInput w={360} accept=".csv,.txt" label={t('payments.file')} onChange={(file) => void load(file)} />
      {loaded && (
        <Text>
          {t('payments.paid')}: {loaded.paid} · {t('payments.toSort')}: {loaded.to_sort} ·{' '}
          {t('payments.known')}: {loaded.known}
        </Text>
      )}

      <Title order={3}>{t('payments.toSort')}</Title>
      {list.data?.length === 0 && <Text>{t('payments.nothing')}</Text>}
      {list.data?.map((payment) => (
        <Unsorted key={payment.id} payment={payment} invoices={open} change={change} />
      ))}

      <Title order={3}>{t('payments.unpaid')}</Title>
      {unpaid.data?.length === 0 && <Text>{t('payments.nothing')}</Text>}
      <Table>
        <Table.Tbody>
          {unpaid.data?.map((invoice) => (
            <Table.Tr key={invoice.id}>
              <Table.Td>{invoice.number}</Table.Td>
              <Table.Td>{invoice.family}</Table.Td>
              <Table.Td>{invoice.owed} Kč</Table.Td>
              <Table.Td>
                {t('invoices.due')} {czech(invoice.due_on)}
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>

      <Title order={3}>{t('payments.moneyBack')}</Title>
      {back.data?.length === 0 && <Text>{t('payments.nothing')}</Text>}
      {back.data?.map((item) => (
        <Group key={item.family_id}>
          <Text>
            {item.family} ({item.students.join(', ')}): {item.amount} Kč
          </Text>
          <Button
            variant="subtle"
            onClick={() => {
              if (!window.confirm(t('payments.confirmPaidBack'))) return
              const url = `/api/billing/money-back/${item.family_id}/paid`
              void back.run(() => api(url, { amount: item.amount }))
            }}
          >
            {t('payments.paidBack')}
          </Button>
        </Group>
      ))}

      <Title order={3}>{t('payments.deposits')}</Title>
      {deposits.data?.length === 0 && <Text>{t('payments.nothing')}</Text>}
      {deposits.data?.map((item) => (
        <Group key={item.rental_id}>
          <Text>
            {item.family} ({item.student}, {item.instrument}): {item.amount} Kč
            {item.keep > 0 && ` · ${t('rentals.keep')}: ${item.keep} Kč, ${item.reason}`}
            {' · '}
            {item.invoice
              ? `${item.invoice} ${item.invoice_paid ? t('invoices.paid') : t('payments.notPaid')}`
              : t('payments.notInvoiced')}
          </Text>
          <Button
            variant="subtle"
            onClick={() => {
              if (!window.confirm(t('payments.confirmPaidBack'))) return
              const url = `/api/billing/deposits/${item.rental_id}/paid`
              void deposits.run(() => api(url, undefined, 'POST'))
            }}
          >
            {t('payments.paidBack')}
          </Button>
        </Group>
      ))}
    </Page>
  )
}

function Unsorted(props: {
  payment: Payment
  invoices: { value: string; label: string }[]
  change: (action: () => Promise<unknown>) => Promise<void>
}) {
  const { payment, invoices, change } = props
  const t = useT()
  const [chosen, setChosen] = useState<string[]>([])
  const url = `/api/billing/payments/${payment.id}`

  return (
    <Group align="flex-end">
      <Text w={360}>
        {czech(payment.date)} · {payment.amount} {payment.currency} · {t('payments.symbol')}{' '}
        {payment.variable_symbol || '–'} · {payment.account_name} {payment.message}
        {payment.source === 'card' && ` · ${t('payments.card')}`}
      </Text>
      <MultiSelect w={320} searchable label={t('payments.invoices')} data={invoices} value={chosen} onChange={setChosen} />
      <Button
        disabled={chosen.length === 0}
        onClick={() => void change(() => api(`${url}/assign`, { invoice_ids: chosen.map(Number) }))}
      >
        {t('payments.assign')}
      </Button>
      <Button
        variant="subtle"
        onClick={() => {
          if (!window.confirm(t('payments.confirmAside'))) return
          void change(() => api(`${url}/set-aside`, undefined, 'POST'))
        }}
      >
        {t('payments.aside')}
      </Button>
    </Group>
  )
}
