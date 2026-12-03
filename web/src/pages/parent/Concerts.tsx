import { Card, Page } from '../../components/ui'
import { fmtDate } from '../../lib/format'
import { useLang } from '../../lib/i18n'
import { usePortal } from './context'

export function ParentConcerts() {
  const { t, lang } = useLang()
  const { portal } = usePortal()
  return (
    <Page title={t('Koncerty', 'Concerts')}>
      {portal.concerts.length === 0 && (
        <p className="muted">{t('Vaše děti teď nemají naplánovaný žádný koncert.', 'No concert with your children is planned.')}</p>
      )}
      {portal.concerts.map((c, i) => (
        <Card key={i} title={c.title}>
          <p>
            {fmtDate(c.date, lang, true)}, {c.start} · {c.building}, {c.room}
          </p>
          <ul>
            {c.pieces.map((p, n) => (
              <li key={n}>
                {p.child}: {p.piece} ({t('učitel', 'teacher')} {p.teacher})
              </li>
            ))}
          </ul>
        </Card>
      ))}
    </Page>
  )
}
