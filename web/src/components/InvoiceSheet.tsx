import { courseName, fmtDate, money, subjectName, termLabel } from '../lib/format'
import { useLang } from '../lib/i18n'
import type { InvoiceDetail, InvoiceLine } from '../lib/types'

export function useLineText() {
  const { t, lang } = useLang()
  return (line: InvoiceLine): string => {
    const d = line.details
    switch (line.kind) {
      case 'course': {
        const partial = d.lessons !== undefined && d.lessons_total !== undefined && d.lessons < d.lessons_total
        return `${d.child}: ${d.course ? courseName(d.course, lang, true) : ''}${
          partial ? ` (${d.lessons} ${t('z', 'of')} ${d.lessons_total} ${t('lekcí', 'lessons')})` : ''
        }`
      }
      case 'discount':
        return `${d.child}: ${t('sourozenecká sleva', 'discount for a second child')} ${d.percent ?? 10} %`
      case 'rent':
        return `${d.child}: ${t('půjčovné za nástroj', 'instrument rent')} (${d.instrument ? subjectName(d.instrument, lang) + ' ' : ''}${d.number})`
      case 'deposit':
        return `${d.child}: ${t('vratná kauce za nástroj', 'refundable instrument deposit')} (${d.number})`
      case 'refund':
        return `${d.child}: ${t('vrácení peněz za neuskutečněnou lekci', 'money back for a lesson that did not take place')} ${
          d.date ? fmtDate(d.date, lang) : ''
        }${d.course ? `, ${courseName(d.course, lang)}` : ''}`
    }
  }
}

export function useInvoiceStatus() {
  const { t, lang } = useLang()
  return (x: { status: string; overdue: boolean; paid_on: string | null }) =>
    x.status === 'paid'
      ? `${t('zaplaceno', 'paid')}${x.paid_on ? ` ${fmtDate(x.paid_on, lang)}` : ''}`
      : x.status === 'cancelled'
        ? t('stornováno', 'cancelled')
        : x.overdue
          ? t('více než 30 dní po splatnosti', 'more than 30 days overdue')
          : t('čeká na platbu', 'waiting for payment')
}

/** The printable invoice. The school does not show VAT. */
export function InvoiceSheet({ invoice }: { invoice: InvoiceDetail }) {
  const { t, lang } = useLang()
  const lineText = useLineText()
  const status = useInvoiceStatus()
  const x = invoice
  return (
    <article className="invoice">
      <h2>
        {t('Faktura', 'Invoice')} {x.number}
      </h2>
      <p>
        {termLabel(x.term, lang)} · <strong>{status(x)}</strong>
      </p>
      {x.status === 'cancelled' && x.cancel_reason && (
        <p>
          {t('Důvod storna', 'Reason for cancelling')}: {x.cancel_reason}
        </p>
      )}
      <div className="invoice-parties">
        <div>
          <h3>{t('Dodavatel', 'Issued by')}</h3>
          <p>
            {x.issuer.name}
            <br />
            {x.issuer.address}
            {x.issuer.company_id && (
              <>
                <br />
                {t('IČO', 'Company ID')}: {x.issuer.company_id}
              </>
            )}
          </p>
        </div>
        <div>
          <h3>{t('Odběratel', 'Billed to')}</h3>
          <p>
            {x.family_name}
            <br />
            {x.address}
          </p>
        </div>
      </div>
      <dl className="facts">
        <dt>{t('Datum vystavení', 'Issued on')}</dt>
        <dd>{fmtDate(x.issued_on, lang)}</dd>
        <dt>{t('Datum splatnosti', 'Due date')}</dt>
        <dd>{fmtDate(x.due_on, lang)}</dd>
        <dt>{t('Bankovní účet', 'Bank account')}</dt>
        <dd>{x.issuer.bank_account}</dd>
        <dt>{t('Variabilní symbol', 'Variable symbol')}</dt>
        <dd>{x.variable_symbol}</dd>
      </dl>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">{t('Položka', 'Item')}</th>
              <th scope="col" className="num">
                {t('Částka', 'Amount')}
              </th>
            </tr>
          </thead>
          <tbody>
            {x.lines.map((line, i) => (
              <tr key={i}>
                <td>{lineText(line)}</td>
                <td className="num">{money(line.amount, lang)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">{t('Celkem k úhradě', 'Total')}</th>
              <td className="num">
                <strong>{money(x.total, lang)}</strong>
              </td>
            </tr>
            {x.status === 'issued' && x.remaining !== x.total && (
              <tr>
                <th scope="row">{t('Zbývá zaplatit', 'Still to pay')}</th>
                <td className="num">{money(x.remaining, lang)}</td>
              </tr>
            )}
          </tfoot>
        </table>
      </div>
    </article>
  )
}
