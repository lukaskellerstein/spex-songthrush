import { Link, useParams } from 'react-router-dom'
import { InvoiceSheet, useInvoiceStatus } from '../../components/InvoiceSheet'
import { ActionButton, Badge, Card, Load, Note, Page, useTitle } from '../../components/ui'
import { api } from '../../lib/api'
import { fmtDate, money, subjectName, termLabel } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import { useLang } from '../../lib/i18n'
import type { InvoiceDetail, Rental } from '../../lib/types'

interface Billing {
  invoices: InvoiceDetail[]
  rentals: Rental[]
  card_test_mode: boolean
}

function PayByCard({ invoice }: { invoice: InvoiceDetail }) {
  const { t, lang } = useLang()
  return (
    <ActionButton
      kind="primary"
      action={async () => {
        const { url } = await api.post<{ url: string }>(`billing/family/invoices/${invoice.id}/pay-card`)
        window.location.assign(url)
      }}
    >
      {t('Zaplatit kartou', 'Pay by card')} ({money(invoice.remaining, lang)})
    </ActionButton>
  )
}

export function ParentInvoices() {
  const { t, lang } = useLang()
  const billing = useGet<Billing>('billing/family/invoices')
  const status = useInvoiceStatus()
  return (
    <Page title={t('Faktury a nástroje', 'Invoices and instruments')}>
      <Load of={billing}>
        {(data) => (
          <>
            <Card title={t('Faktury', 'Invoices')}>
              {data.invoices.length === 0 && <p className="muted">{t('Zatím žádné faktury.', 'No invoices yet.')}</p>}
              <ul className="list">
                {data.invoices.map((x) => (
                  <li key={x.id}>
                    <p>
                      <strong>
                        {x.number} · {money(x.total, lang)}
                      </strong>{' '}
                      <Badge kind={x.status === 'paid' ? 'ok' : x.overdue ? 'bad' : 'warn'}>{status(x)}</Badge>
                      <br />
                      {termLabel(x.term, lang)} · {t('splatnost', 'due')} {fmtDate(x.due_on, lang)}
                    </p>
                    <div className="buttons">
                      <Link className="button" to={`/portal/invoices/${x.id}`}>
                        {t('Zobrazit / vytisknout', 'View / print')}
                      </Link>
                      {x.status === 'issued' && <PayByCard invoice={x} />}
                    </div>
                  </li>
                ))}
              </ul>
              {data.invoices.some((x) => x.status === 'issued') && (
                <p className="muted">
                  {t(
                    'Zaplatit můžete převodem (účet a variabilní symbol jsou na faktuře) nebo kartou. Převod se projeví až po načtení bankovního výpisu, zhruba do týdne.',
                    'You can pay by bank transfer (account and variable symbol are on the invoice) or by card. A transfer shows here after the office loads the bank statement, within about a week.',
                  )}
                </p>
              )}
              {data.card_test_mode && (
                <Note kind="warn">
                  {t('Platby kartou jsou zatím ve zkušebním režimu: žádné peníze se neposílají.', 'Card payments are in test mode: no money moves.')}
                </Note>
              )}
            </Card>
            <Card title={t('Půjčené nástroje', 'Rented instruments')}>
              {data.rentals.length === 0 && <p className="muted">{t('Žádné.', 'None.')}</p>}
              <ul className="list">
                {data.rentals.map((r) => (
                  <li key={r.id}>
                    <strong>
                      {subjectName(r.kind, lang)} {r.size} ({r.number})
                    </strong>{' '}
                    · {r.child}
                    <br />
                    {t('půjčeno', 'rented on')} {fmtDate(r.rented_on, lang)}
                    {r.returned_on && (
                      <>
                        {' '}
                        · {t('vráceno', 'returned on')} {fmtDate(r.returned_on, lang)} (
                        {r.return_condition === 'good' ? t('v pořádku', 'in good condition') : t('poškozené', 'damaged')})
                      </>
                    )}
                    {r.deposit_returned_on && (
                      <>
                        {' '}
                        · {t('kauce vrácena', 'deposit paid back on')} {fmtDate(r.deposit_returned_on, lang)}
                      </>
                    )}
                  </li>
                ))}
              </ul>
            </Card>
          </>
        )}
      </Load>
    </Page>
  )
}

export function ParentInvoice() {
  const { t } = useLang()
  const { id } = useParams()
  useTitle(t('Faktura', 'Invoice'))
  const billing = useGet<Billing>('billing/family/invoices')
  return (
    <>
      <p className="no-print">
        <Link to="/portal/invoices">← {t('Zpět na faktury', 'Back to invoices')}</Link>
      </p>
      <Load of={billing}>
        {(data) => {
          const invoice = data.invoices.find((x) => x.id === id)
          if (!invoice) return <Note kind="error">{t('Faktura nenalezena.', 'Invoice not found.')}</Note>
          return (
            <>
              <InvoiceSheet invoice={invoice} />
              <div className="buttons no-print">
                <button type="button" onClick={() => window.print()}>
                  {t('Vytisknout', 'Print')}
                </button>
                {invoice.status === 'issued' && <PayByCard invoice={invoice} />}
              </div>
            </>
          )
        }}
      </Load>
    </>
  )
}
