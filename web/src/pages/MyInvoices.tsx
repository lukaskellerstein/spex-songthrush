// A parent sees their invoices, pays them by card and downloads them in the page's language.
import { Alert, Anchor, Button, Table, Text } from '@mantine/core'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { useLanguage, useT } from '../i18n'
import { useData } from '../useData'
import type { Invoice } from './Invoices'
import { Page } from './Page'

export function MyInvoices() {
  const t = useT()
  const language = useLanguage()
  const locale = language === 'cs' ? 'cs-CZ' : 'en-GB'
  const { data, error, run } = useData<Invoice[]>('/api/billing/my/invoices')
  const [search] = useSearchParams()
  const card = search.get('card') // the card page sends the parent back with its result

  function pay(invoice: Invoice) {
    void run(async () => {
      const url = `/api/billing/my/invoices/${invoice.id}/card`
      const page = await api<{ url: string }>(url, { language })
      window.location.assign(page.url)
    })
  }

  return (
    <Page title="nav.myInvoices" error={error}>
      {card === 'paid' && <Alert color="green">{t('invoices.cardPaid')}</Alert>}
      {card === 'failed' && <Alert color="red">{t('invoices.cardFailed')}</Alert>}
      {data?.length === 0 && <Text>{t('invoices.none')}</Text>}
      <Table>
        <Table.Tbody>
          {data?.map((invoice) => (
            <Table.Tr key={invoice.id}>
              <Table.Td>{invoice.number}</Table.Td>
              <Table.Td>{invoice.total} Kč</Table.Td>
              <Table.Td>
                {t('invoices.due')} {new Date(invoice.due_on).toLocaleDateString(locale)}
              </Table.Td>
              <Table.Td>
                {invoice.state === 'cancelled' && t('invoices.cancelled')}
                {invoice.state === 'paid' && t('invoices.paid')}
                {invoice.state === 'sent' && invoice.owed > 0 && (
                  <Button onClick={() => pay(invoice)}>
                    {t('invoices.payByCard')} ({invoice.owed} Kč)
                  </Button>
                )}
              </Table.Td>
              <Table.Td>
                <Anchor href={`/api/billing/my/invoices/${invoice.id}/pdf?lang=${language}`}>
                  {t('invoices.download')}
                </Anchor>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Page>
  )
}
