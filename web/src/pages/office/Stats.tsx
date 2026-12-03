import { Card, Load, Page, Table } from '../../components/ui'
import { query } from '../../lib/api'
import { courseName, fmtMonth, money } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { Course, Term } from '../../lib/types'
import { WithTerm } from './common'
import type { Unpaid } from './Overview'

interface Numbers {
  students: (Course & { students: number; waiting: number })[]
  rooms: { room: string; building: string; booked_minutes: number; open_minutes: number; percent: number }[]
  teacher_hours: { teacher: string; month: string; hours: number }[]
  courses: (Course & { attended: number; excused: number; not_excused: number; cancelled: number; held: number })[]
}

const num = (value: number) => new Intl.NumberFormat('cs-CZ', { maximumFractionDigits: 2 }).format(value)

function TermNumbers({ term }: { term: Term }) {
  const stats = useGet<Numbers>(`school/office/stats${query({ term_id: term.id })}`)
  return (
    <Load of={stats}>
      {(d) => (
        <>
          <Card title="Žáci a čekací listina">
            <Table head={['Nástroj / kurz', 'Žáků', 'Čeká']}>
              {d.students.map((s, i) => (
                <tr key={i}>
                  <td>{courseName(s, 'cs')}</td>
                  <td className="num">{s.students}</td>
                  <td className="num">{s.waiting}</td>
                </tr>
              ))}
            </Table>
          </Card>
          <Card title="Naplnění učeben v týdnu">
            <Table head={['Učebna', 'Obsazeno hodin', 'Otevřeno hodin', 'Naplnění']}>
              {d.rooms.map((r) => (
                <tr key={`${r.building}-${r.room}`}>
                  <td>
                    {r.building}, {r.room}
                  </td>
                  <td className="num">{num(r.booked_minutes / 60)}</td>
                  <td className="num">{num(r.open_minutes / 60)}</td>
                  <td>
                    <meter min={0} max={100} value={r.percent} aria-label={`Naplnění ${r.room}`} /> {r.percent} %
                  </td>
                </tr>
              ))}
            </Table>
          </Card>
          <Card title="Odučené hodiny učitelů po měsících">
            <Table head={['Měsíc', 'Učitel', 'Hodin']} empty="Zatím žádné zapsané lekce.">
              {d.teacher_hours.map((h, i) => (
                <tr key={i}>
                  <td>{fmtMonth(h.month, 'cs')}</td>
                  <td>{h.teacher}</td>
                  <td className="num">{num(h.hours)}</td>
                </tr>
              ))}
            </Table>
          </Card>
          <Card title="Lekce podle kurzů">
            <p className="muted">Přítomen / omluven / neomluven se počítá po žácích, odučené a zrušené po lekcích.</p>
            <Table head={['Nástroj / kurz', 'Odučené lekce', 'Přítomen', 'Omluven', 'Neomluven', 'Zrušené lekce']}>
              {d.courses.map((c, i) => (
                <tr key={i}>
                  <td>{courseName(c, 'cs')}</td>
                  <td className="num">{c.held}</td>
                  <td className="num">{c.attended}</td>
                  <td className="num">{c.excused}</td>
                  <td className="num">{c.not_excused}</td>
                  <td className="num">{c.cancelled}</td>
                </tr>
              ))}
            </Table>
          </Card>
        </>
      )}
    </Load>
  )
}

export function Stats() {
  const unpaid = useGet<Unpaid>('billing/office/unpaid')
  return (
    <Page title="Čísla o škole">
      <Card title="Nezaplacené faktury">
        <Load of={unpaid}>
          {(u) => (
            <p>
              {u.invoices.length} faktur, dluh <strong>{money(u.owed, 'cs')}</strong>, z toho přes 30 dní{' '}
              <strong>{money(u.overdue_owed, 'cs')}</strong>.
            </p>
          )}
        </Load>
      </Card>
      <WithTerm>{(term) => <TermNumbers term={term} />}</WithTerm>
    </Page>
  )
}
