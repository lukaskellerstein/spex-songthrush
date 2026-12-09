import { ActionButton, Badge, Card, Load, Note, Page } from '../../components/ui'
import { api } from '../../lib/api'
import { fmtDate, money } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import { useLang } from '../../lib/i18n'
import type { SummerBooking, SummerCourse } from '../../lib/types'

interface Offered {
  courses: (SummerCourse & {
    open: boolean
    free: number
    bookings: SummerBooking[]
    children: { id: string; name: string }[]
  })[]
  age_min: number
  age_max: number
  card_test_mode: boolean
}

export function ParentSummerCourse() {
  const { t, lang } = useLang()
  const offered = useGet<Offered>('billing/family/summer-courses')
  return (
    <Page title={t('Letní kurz', 'Summer course')}>
      <Load of={offered}>
        {(data) => (
          <>
            {data.courses.length === 0 && (
              <p className="muted">{t('Teď žádný letní kurz nenabízíme.', 'There is no summer course to book now.')}</p>
            )}
            {data.courses.map((c) => (
              <Card key={c.id} title={`${fmtDate(c.first_day, lang)} – ${fmtDate(c.last_day, lang)}`}>
                <p>
                  {t('Pět dopolední po sobě', 'Five mornings in a row')}, {c.start}–{c.end} · {c.building}, {c.room}
                  <br />
                  {t(`Pro děti od ${data.age_min} do ${data.age_max} let.`, `For children from ${data.age_min} to ${data.age_max} years.`)}
                  {c.price !== null && (
                    <>
                      {' '}
                      {t('Cena', 'Price')}: <strong>{money(c.price, lang)}</strong>
                    </>
                  )}
                </p>
                {c.cancelled && <Note kind="warn">{t('Tento kurz je zrušený.', 'This course is cancelled.')}</Note>}
                {c.bookings.length > 0 && (
                  <ul className="list">
                    {c.bookings.map((b) => (
                      <li key={b.id}>
                        {b.child}: {money(b.amount, lang)}{' '}
                        {b.status === 'booked' ? (
                          <Badge kind="ok">{t('místo zaplaceno', 'place paid')}</Badge>
                        ) : b.status === 'refunded' ? (
                          <Badge>{t('vráceno na kartu', 'returned to the card')}</Badge>
                        ) : (
                          <Badge kind="warn">{t('vracíme na kartu', 'being returned to the card')}</Badge>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
                {c.open && (
                  <>
                    <p className="muted">
                      {t(
                        `Volných míst: ${c.free} z ${c.places}. Platí se hned kartou, faktura se nevystavuje. Pokud do ${fmtDate(c.decided_on, lang)} nebude přihlášeno alespoň ${c.minimum} dětí, kurz zrušíme a peníze vrátíme na kartu.`,
                        `Free places: ${c.free} of ${c.places}. You pay by card at once, with no invoice. If fewer than ${c.minimum} children have booked by ${fmtDate(c.decided_on, lang)}, we cancel the course and the money goes back to your card.`,
                      )}
                    </p>
                    {c.free === 0 ? (
                      <Note kind="warn">{t('Kurz je plný.', 'The course is full.')}</Note>
                    ) : c.children.length === 0 ? (
                      <p className="muted">{t('Žádné další dítě z vaší rodiny teď přihlásit nelze.', 'There is no other child of your family to book.')}</p>
                    ) : (
                      <div className="buttons">
                        {c.children.map((child) => (
                          <ActionButton
                            key={child.id}
                            kind="primary"
                            action={async () => {
                              const { url } = await api.post<{ url: string }>(`billing/family/summer-courses/${c.id}/book`, {
                                child_id: child.id,
                              })
                              window.location.assign(url)
                            }}
                          >
                            {t('Přihlásit a zaplatit', 'Book and pay')}: {child.name}
                          </ActionButton>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </Card>
            ))}
            {data.card_test_mode && (
              <Note kind="warn">
                {t('Platby kartou jsou zatím ve zkušebním režimu: žádné peníze se neposílají.', 'Card payments are in test mode: no money moves.')}
              </Note>
            )}
          </>
        )}
      </Load>
    </Page>
  )
}
