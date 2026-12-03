/* Invoices, the bank statement, payments, unpaid invoices and money back. */
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { InvoiceSheet, useLineText } from '../../components/InvoiceSheet'
import { ActionButton, Badge, Card, Expand, Field, Form, Load, Note, Page, Table, useAction, useTitle } from '../../components/ui'
import { api, query } from '../../lib/api'
import { addDays, courseName, fmtDate, money, termLabel, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { Course, Invoice, InvoiceDetail, InvoiceLine } from '../../lib/types'
import type { Unpaid } from './Overview'

interface BillingTerm {
  id: string
  label: string
  start: string
}

interface Preview {
  term: string
  start: string
  total: number
  invoices: { family_id: string; family_name: string; total: number; lines: InvoiceLine[] }[]
}

function InvoicePreview({ term }: { term: BillingTerm }) {
  const preview = useGet<Preview>(`billing/office/invoicing/${term.id}`)
  const lineText = useLineText()
  const [unselected, setUnselected] = useState<Set<string>>(new Set())
  const { busy, run, feedback } = useAction()
  const suggested = addDays(term.start, -14)

  return (
    <>
      <Note kind={today() >= suggested ? 'info' : 'warn'}>
        Doporučené datum vystavení (dva týdny před začátkem pololetí): <strong>{fmtDate(suggested, 'cs')}</strong>.
      </Note>
      {feedback}
      <Load of={preview}>
        {(data) => {
          const selected = data.invoices.filter((x) => !unselected.has(x.family_id))
          const issue = (familyIds: string[] | null, count: number, sum: number) => {
            if (!window.confirm(`Vystavit ${count} faktur v celkové výši ${money(sum, 'cs')}? Faktury se hned pošlou rodinám.`)) return
            void run(async () => {
              const result = await api.post<{ issued: number; numbers: string[] }>(`billing/office/invoicing/${term.id}`, {
                family_ids: familyIds,
              })
              preview.reload()
              return `Vystaveno faktur: ${result.issued}${result.numbers.length ? ` (${result.numbers[0]} – ${result.numbers.at(-1)})` : ''}.`
            })
          }
          if (!data.invoices.length) return <p>Pro toto pololetí není nic k fakturaci.</p>
          return (
            <>
              <p>
                Rodin: {data.invoices.length}, celkem {money(data.total, 'cs')}. Vybráno: {selected.length}.
              </p>
              <div className="buttons">
                <button type="button" className="primary" disabled={busy} onClick={() => issue(null, data.invoices.length, data.total)}>
                  Vystavit všechny
                </button>
                <button
                  type="button"
                  disabled={busy || !selected.length}
                  onClick={() =>
                    issue(
                      selected.map((x) => x.family_id),
                      selected.length,
                      selected.reduce((sum, x) => sum + x.total, 0),
                    )
                  }
                >
                  Vystavit vybrané
                </button>
                <button type="button" onClick={() => setUnselected(new Set())}>
                  Vybrat vše
                </button>
                <button type="button" onClick={() => setUnselected(new Set(data.invoices.map((x) => x.family_id)))}>
                  Zrušit výběr
                </button>
              </div>
              <Table head={['Vybrat', 'Rodina a řádky', 'Celkem']}>
                {data.invoices.map((x) => (
                  <tr key={x.family_id}>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`Vybrat rodinu ${x.family_name}`}
                        checked={!unselected.has(x.family_id)}
                        onChange={(e) => {
                          const next = new Set(unselected)
                          if (e.target.checked) next.delete(x.family_id)
                          else next.add(x.family_id)
                          setUnselected(next)
                        }}
                      />
                    </td>
                    <td>
                      <strong>{x.family_name}</strong>
                      <ul>
                        {x.lines.map((line, i) => (
                          <li key={i}>
                            {lineText(line)}: {money(line.amount, 'cs')}
                          </li>
                        ))}
                      </ul>
                    </td>
                    <td className="num">{money(x.total, 'cs')}</td>
                  </tr>
                ))}
              </Table>
            </>
          )
        }}
      </Load>
    </>
  )
}

export function Invoicing() {
  const terms = useGet<BillingTerm[]>('billing/office/terms')
  const [chosen, setChosen] = useState('')
  return (
    <Page title="Vystavení faktur" intro="Náhled ukazuje jen to, co z pololetí ještě na žádné faktuře není.">
      <Load of={terms}>
        {(list) => {
          // The usual job is invoicing the next term before it starts.
          const next = list.find((t) => t.start > today())
          const running = [...list].reverse().find((t) => t.start <= today())
          const fallback = next && addDays(next.start, -45) <= today() ? next : (running ?? next)
          const term = list.find((t) => t.id === chosen) ?? fallback
          if (!term) return <p>Zatím není žádné pololetí.</p>
          return (
            <>
              <div className="toolbar">
                <Field label="Pololetí">
                  <select value={term.id} onChange={(e) => setChosen(e.target.value)}>
                    {list.map((t) => (
                      <option key={t.id} value={t.id}>
                        {termLabel(t.label, 'cs')}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>
              <InvoicePreview key={term.id} term={term} />
            </>
          )
        }}
      </Load>
    </Page>
  )
}

const statusBadge = (x: Invoice) =>
  x.status === 'paid' ? (
    <Badge kind="ok">zaplaceno</Badge>
  ) : x.status === 'cancelled' ? (
    <Badge>stornováno</Badge>
  ) : x.overdue ? (
    <Badge kind="bad">30+ dní po splatnosti</Badge>
  ) : (
    <Badge kind="warn">nezaplaceno</Badge>
  )

export function Invoices() {
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const invoices = useGet<Invoice[]>(`billing/office/invoices${query({ status })}`)
  return (
    <Page title="Faktury">
      <div className="toolbar">
        <Field label="Stav">
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">všechny</option>
            <option value="issued">nezaplacené</option>
            <option value="paid">zaplacené</option>
            <option value="cancelled">stornované</option>
          </select>
        </Field>
        <Field label="Hledat číslo, symbol nebo rodinu">
          <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
        </Field>
      </div>
      <Load of={invoices}>
        {(list) => (
          <Table head={['Číslo', 'Rodina', 'Pololetí', 'Splatnost', 'Částka', 'Stav']}>
            {list
              .filter((x) => `${x.number} ${x.variable_symbol} ${x.family_name}`.toLowerCase().includes(search.toLowerCase()))
              .map((x) => (
                <tr key={x.id}>
                  <td>
                    <Link to={`/office/invoices/${x.id}`}>{x.number}</Link>
                  </td>
                  <td>{x.family_name}</td>
                  <td>{termLabel(x.term, 'cs')}</td>
                  <td>{fmtDate(x.due_on, 'cs')}</td>
                  <td className="num">{money(x.total, 'cs')}</td>
                  <td>{statusBadge(x)}</td>
                </tr>
              ))}
          </Table>
        )}
      </Load>
    </Page>
  )
}

export function InvoicePage() {
  const { id = '' } = useParams()
  const invoice = useGet<InvoiceDetail>(`billing/office/invoices/${id}`)
  useTitle('Faktura')
  return (
    <>
      <p className="no-print">
        <Link to="/office/invoices">← Zpět na faktury</Link>
      </p>
      <Load of={invoice}>
        {(x) => (
          <>
            <InvoiceSheet invoice={x} />
            <div className="buttons no-print">
              <button type="button" onClick={() => window.print()}>
                Vytisknout
              </button>
              <Link className="button" to={`/office/families/${x.family_id}`}>
                Karta rodiny
              </Link>
              {x.status !== 'cancelled' && (
                <Expand label="Stornovat fakturu" kind="danger">
                  {() => (
                    <Form
                      submit="Stornovat"
                      confirm={`Opravdu stornovat fakturu ${x.number}? Číslo zůstane obsazené.`}
                      onSubmit={async (v) => {
                        await api.post(`billing/office/invoices/${x.id}/cancel`, { reason: v.text('reason') })
                        invoice.reload()
                        return 'Faktura stornována.'
                      }}
                    >
                      <Field label="Důvod storna (uvidí rodiče)">
                        <input name="reason" required maxLength={300} />
                      </Field>
                    </Form>
                  )}
                </Expand>
              )}
            </div>
          </>
        )}
      </Load>
    </>
  )
}

export function BankStatement() {
  const [result, setResult] = useState<{ paid: number; to_sort: number; already_loaded: number; outgoing: number } | null>(null)
  return (
    <Page title="Bankovní výpis" intro="Stáhněte z banky výpis jako soubor CSV a nahrajte ho sem. Stejnou platbu systém nezapočítá dvakrát.">
      <Card>
        <Form
          submit="Nahrát výpis"
          reset
          onSubmit={async (v) => {
            setResult(null)
            const body = new FormData()
            body.set('file', v.data.get('file') as File)
            setResult(await api.post('billing/office/bank-statement', body))
          }}
        >
          <Field label="Soubor s výpisem" hint="První řádek: date;amount;currency;variable_symbol;account_name;message">
            <input name="file" type="file" accept=".csv,.txt,text/csv" required />
          </Field>
        </Form>
      </Card>
      {result && (
        <Note kind="ok">
          <p>Výpis nahrán.</p>
          <ul>
            <li>zaplacené faktury: {result.paid}</li>
            <li>
              k roztřídění: {result.to_sort} {result.to_sort > 0 && <Link to="/office/payments">(otevřít)</Link>}
            </li>
            <li>už nahrané dříve: {result.already_loaded}</li>
            <li>odchozí platby (přeskočeny): {result.outgoing}</li>
          </ul>
        </Note>
      )}
    </Page>
  )
}

interface Payment {
  id: string
  source: 'bank' | 'card'
  date: string
  amount: number
  currency: string
  variable_symbol: string
  account_name: string
  message: string
  status: string
  reason: string
  note: string
  invoice: string | null
}

const REASONS: Record<string, string> = {
  currency: 'jiná měna',
  no_symbol: 'chybí variabilní symbol',
  unknown_symbol: 'neznámý variabilní symbol',
  already_paid: 'faktura už je zaplacená',
  invoice_cancelled: 'faktura je stornovaná',
  wrong_amount: 'nesouhlasí částka',
  reopened: 'vráceno k novému roztřídění',
}

/** "20260001" typed instead of "2026-0001" is the same invoice. */
const invoiceNumber = (text: string) => text.replace(/^(\d{4})\s*(\d{4,})$/, '$1-$2')

export function Payments() {
  const [status, setStatus] = useState('unmatched')
  const payments = useGet<Payment[]>(`billing/office/payments${query({ status })}`)
  return (
    <Page title="Platby k vyřízení">
      <div className="toolbar">
        <Field label="Seznam">
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="unmatched">k roztřídění</option>
            <option value="dismissed">odložené (s poznámkou)</option>
            <option value="matched">přiřazené k fakturám</option>
          </select>
        </Field>
      </div>
      <Load of={payments}>
        {(list) => (
          <div className="card">
            <ul className="list">
              {!list.length && <li className="muted">Nic tu není.</li>}
              {list.map((p) => (
                <li key={p.id}>
                  <p>
                    <strong>
                      {fmtDate(p.date, 'cs')} · {p.currency === 'CZK' ? money(p.amount, 'cs') : `${p.amount} ${p.currency}`}
                    </strong>{' '}
                    · {p.account_name} · {p.source === 'card' ? 'kartou' : 'převodem'}
                    <br />
                    VS: {p.variable_symbol || '—'} · {p.message}
                    {p.status === 'unmatched' && p.reason && (
                      <>
                        <br />
                        <Badge kind="warn">{REASONS[p.reason] ?? 'potřebuje kontrolu'}</Badge>
                      </>
                    )}
                    {p.note && (
                      <>
                        <br />
                        Poznámka: {p.note}
                      </>
                    )}
                    {p.invoice && (
                      <>
                        <br />
                        Faktura {p.invoice}
                      </>
                    )}
                  </p>
                  {p.status === 'unmatched' ? (
                    <div className="buttons">
                      {p.currency === 'CZK' && (
                        <Expand label="Přiřadit k faktuře">
                          {() => (
                            <Form
                              submit="Přiřadit"
                              onSubmit={async (v) => {
                                await api.post(`billing/office/payments/${p.id}/assign`, {
                                  invoice_number: invoiceNumber(v.text('number')),
                                })
                                payments.reload()
                              }}
                            >
                              <Field label="Číslo faktury" hint="Např. 2026-0001">
                                <input name="number" required maxLength={20} />
                              </Field>
                            </Form>
                          )}
                        </Expand>
                      )}
                      <Expand label="Odložit s poznámkou">
                        {() => (
                          <Form
                            submit="Odložit"
                            onSubmit={async (v) => {
                              await api.post(`billing/office/payments/${p.id}/dismiss`, { note: v.text('note') })
                              payments.reload()
                            }}
                          >
                            <Field label="Poznámka">
                              <input name="note" required maxLength={300} />
                            </Field>
                          </Form>
                        )}
                      </Expand>
                    </div>
                  ) : (
                    !(p.source === 'card' && p.status === 'matched') && (
                      <ActionButton
                        confirm="Vrátit platbu k roztřídění?"
                        action={async () => {
                          await api.post(`billing/office/payments/${p.id}/reopen`)
                          payments.reload()
                        }}
                      >
                        Vrátit k roztřídění
                      </ActionButton>
                    )
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
      </Load>
    </Page>
  )
}

export function UnpaidPage() {
  const unpaid = useGet<Unpaid>('billing/office/unpaid')
  return (
    <Page title="Nezaplacené faktury">
      <Load of={unpaid}>
        {(data) => {
          const table = (rows: Invoice[], highlight: boolean) => (
            <Table head={['Číslo', 'Rodina', 'Splatnost', 'Dluží']} empty="Žádné.">
              {rows.map((x) => (
                <tr key={x.id} className={highlight ? 'highlight' : undefined}>
                  <td>
                    <Link to={`/office/invoices/${x.id}`}>{x.number}</Link>
                  </td>
                  <td>
                    <Link to={`/office/families/${x.family_id}`}>{x.family_name}</Link>
                  </td>
                  <td>{fmtDate(x.due_on, 'cs')}</td>
                  <td className="num">{money(x.remaining, 'cs')}</td>
                </tr>
              ))}
            </Table>
          )
          return (
            <>
              <p>
                Celkem dluh: <strong>{money(data.owed, 'cs')}</strong>, z toho přes 30 dní:{' '}
                <strong>{money(data.overdue_owed, 'cs')}</strong>.
              </p>
              <h2>Více než 30 dní po splatnosti</h2>
              {table(
                data.invoices.filter((x) => x.overdue),
                true,
              )}
              <h2>Ostatní nezaplacené</h2>
              {table(
                data.invoices.filter((x) => !x.overdue),
                false,
              )}
            </>
          )
        }}
      </Load>
    </Page>
  )
}

interface Refund {
  family_id: string
  family: string
  left: boolean
  lesson_id: string
  child_id: string
  child: string
  amount: number
  course: Course
  date: string
}

export function Refunds() {
  const refunds = useGet<Refund[]>('billing/office/refunds')
  return (
    <Page
      title="Peníze k vrácení"
      intro="Za zrušené lekce bez náhrady. Obvykle se odečtou na další faktuře; rodině, která už fakturu nedostane, je vyplaťte ručně."
    >
      <Load of={refunds}>
        {(list) => (
          <Table head={['Rodina', 'Za lekci', 'Částka', '']} empty="Nikomu nic nedlužíme.">
            {list.map((r) => (
              <tr key={`${r.lesson_id}-${r.child_id}`}>
                <td>
                  <Link to={`/office/families/${r.family_id}`}>{r.family}</Link> {r.left && <Badge kind="warn">odešli</Badge>}
                </td>
                <td>
                  {r.child}, {courseName(r.course, 'cs')}, {fmtDate(r.date, 'cs')}
                </td>
                <td className="num">{money(r.amount, 'cs')}</td>
                <td>
                  <ActionButton
                    confirm={`Potvrdit, že jste ${money(r.amount, 'cs')} rodině ${r.family} vyplatili ručně?`}
                    action={async () => {
                      await api.post(`billing/office/refunds/${r.lesson_id}/${r.child_id}/paid`)
                      refunds.reload()
                    }}
                  >
                    Vyplaceno ručně
                  </ActionButton>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Load>
    </Page>
  )
}
