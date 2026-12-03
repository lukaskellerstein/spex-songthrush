import { useState } from 'react'
import { ActionButton, Badge, Field, Load, Note, Page, Table } from '../../components/ui'
import { api } from '../../lib/api'
import { addDays, courseName, fmtDate, fmtMoment, fmtMonth, money, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { Course } from '../../lib/types'

interface MonthView {
  month: string
  closed: boolean
  closed_at?: string
  closed_by?: string
  unmarked: { date: string; teacher: string; course: Course }[]
  rows: {
    teacher_id: string
    teacher: string
    individual_minutes: number
    group_minutes: number
    individual_rate: number | null
    group_rate: number | null
    pay: number | null
  }[]
}

const hours = (minutes: number) => new Intl.NumberFormat('cs-CZ', { maximumFractionDigits: 2 }).format(minutes / 60)

export function TeacherPay() {
  const lastMonth = addDays(`${today().slice(0, 7)}-01`, -1).slice(0, 7)
  const [month, setMonth] = useState(lastMonth)
  const valid = /^\d{4}-\d{2}$/.test(month)
  const view = useGet<MonthView>(valid ? `billing/office/pay/${month}` : null)
  const closed = useGet<string[]>('billing/office/months')

  return (
    <Page title="Odměny učitelů">
      <div className="toolbar">
        <Field label="Měsíc">
          <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} />
        </Field>
      </div>
      {closed.data && closed.data.length > 0 && (
        <p className="muted">Uzavřené měsíce: {closed.data.map((m) => fmtMonth(m, 'cs')).join(', ')}</p>
      )}
      {valid && (
        <Load of={view}>
          {(d) => (
            <>
              <h2>
                {fmtMonth(d.month, 'cs')} {d.closed ? <Badge kind="ok">uzavřeno</Badge> : <Badge kind="warn">otevřený</Badge>}
              </h2>
              {d.closed && d.closed_at && (
                <p>
                  Uzavřel(a) {d.closed_by}, {fmtMoment(d.closed_at, 'cs')}.
                </p>
              )}
              {d.unmarked.length > 0 && (
                <>
                  <Note kind="warn">Nezapsané lekce: {d.unmarked.length}. Dokud nejsou zapsané, měsíc nelze uzavřít.</Note>
                  <Table head={['Datum', 'Učitel', 'Kurz']}>
                    {d.unmarked.map((u, i) => (
                      <tr key={i}>
                        <td>{fmtDate(u.date, 'cs')}</td>
                        <td>{u.teacher}</td>
                        <td>{courseName(u.course, 'cs')}</td>
                      </tr>
                    ))}
                  </Table>
                </>
              )}
              <Table head={['Učitel', 'Individuální (h)', 'Sazba', 'Skupinové (h)', 'Sazba', 'Odměna']} empty="Žádné odučené hodiny.">
                {d.rows.map((r) => (
                  <tr key={r.teacher_id}>
                    <td>{r.teacher}</td>
                    <td className="num">{hours(r.individual_minutes)}</td>
                    <td className="num">{r.individual_rate === null ? 'chybí' : money(r.individual_rate, 'cs')}</td>
                    <td className="num">{hours(r.group_minutes)}</td>
                    <td className="num">{r.group_rate === null ? 'chybí' : money(r.group_rate, 'cs')}</td>
                    <td className="num">{r.pay === null ? '—' : money(r.pay, 'cs')}</td>
                  </tr>
                ))}
              </Table>
              {d.rows.length > 0 && (
                <p>
                  Celkem: <strong>{money(d.rows.reduce((sum, r) => sum + (r.pay ?? 0), 0), 'cs')}</strong>
                </p>
              )}
              {d.closed ? (
                <a className="button primary" href={`/api/billing/office/pay/${d.month}/export.csv`} download>
                  Stáhnout CSV pro účetní
                </a>
              ) : (
                <ActionButton
                  kind="primary"
                  disabled={d.unmarked.length > 0}
                  confirm={`Uzavřít ${fmtMonth(d.month, 'cs')}? Uzavřený měsíc už nelze nikdy změnit.`}
                  action={async () => {
                    await api.post(`billing/office/pay/${d.month}/close`)
                    view.reload()
                    closed.reload()
                  }}
                >
                  Uzavřít měsíc
                </ActionButton>
              )}
            </>
          )}
        </Load>
      )}
    </Page>
  )
}
