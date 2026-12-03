// A parent sees their invoices and downloads them in the language of the page.
import { Anchor, Table, Text } from '@mantine/core'
import { useLanguage, useT } from '../i18n'
import { useData } from '../useData'
import type { Invoice } from './Invoices'
import { Page } from './Page'

export function MyInvoices() {
  const t = useT()
  const language = useLanguage()
  const locale = language === 'cs' ? 'cs-CZ' : 'en-GB'
  const { data, error } = useData<Invoice[]>('/api/billing/my/invoices')

  return (
    <Page title="nav.myInvoices" error={error}>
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
              <Table.Td>{invoice.state === 'cancelled' && t('invoices.cancelled')}</Table.Td>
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
