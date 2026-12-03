import { Link } from 'react-router-dom'
import { Load, Page } from '../../components/ui'
import { money } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import { useAuth } from '../../lib/auth'
import type { Invoice } from '../../lib/types'

export interface Unpaid {
  invoices: Invoice[]
  owed: number
  overdue_owed: number
}

function Stat({ to, value, label }: { to: string; value: React.ReactNode; label: string }) {
  return (
    <Link to={to} className="card">
      <span className="stat">{value}</span>
      {label}
    </Link>
  )
}

export function Overview() {
  const { me } = useAuth()
  const summary = useGet<{ new_applications: number; waiting: number; pending_offers: number; lessons_to_move: number }>(
    'school/office/summary',
  )
  const unpaid = useGet<Unpaid>('billing/office/unpaid')
  const payments = useGet<unknown[]>('billing/office/payments?status=unmatched')
  const refunds = useGet<unknown[]>('billing/office/refunds')

  return (
    <Page title="Přehled: co čeká">
      <Load of={summary}>
        {(s) => (
          <div className="cards">
            <Stat to="/office/applications" value={s.new_applications} label="nových přihlášek" />
            <Stat to="/office/applications" value={s.pending_offers} label="nabídek čeká na odpověď" />
            <Stat to="/office/waiting-list" value={s.waiting} label="na čekací listině" />
            <Stat to="/office/lessons" value={s.lessons_to_move} label="skupinových lekcí k přesunutí" />
          </div>
        )}
      </Load>
      <Load of={unpaid}>
        {(u) => (
          <div className="cards">
            <Stat
              to="/office/unpaid"
              value={u.invoices.filter((x) => x.overdue).length}
              label={`faktur přes 30 dní po splatnosti (${money(u.overdue_owed, 'cs')})`}
            />
            <Stat to="/office/unpaid" value={money(u.owed, 'cs')} label="celkem čeká na zaplacení" />
            <Load of={payments}>{(p) => <Stat to="/office/payments" value={p.length} label="plateb k roztřídění" />}</Load>
            <Load of={refunds}>{(r) => <Stat to="/office/refunds" value={r.length} label="vratek peněz rodinám" />}</Load>
          </div>
        )}
      </Load>
      {me?.role === 'director' && (
        <p>
          Pro ředitele: <Link to="/office/stats">čísla o škole</Link>, <Link to="/office/prices">ceny</Link>,{' '}
          <Link to="/office/rates">sazby učitelů</Link>, <Link to="/office/accounts">účty kanceláře</Link>.
        </p>
      )}
    </Page>
  )
}
