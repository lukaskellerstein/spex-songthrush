import { ActionButton, Card, Expand, Load, Note, Page } from '../../components/ui'
import { api, query } from '../../lib/api'
import { courseName, endTime, fmtDate, hasStarted } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import { useLang } from '../../lib/i18n'
import type { Place, Portal } from '../../lib/types'
import { usePortal } from './context'

type FreeTime = Place & { id: string; date: string; start: string; duration: number; teacher_name: string }

function FreeTimes({ right, onBooked }: { right: Portal['makeup_rights'][number]; onBooked: () => void }) {
  const { t, lang } = useLang()
  const times = useGet<FreeTime[]>(
    `school/family/makeup-times${query({ lesson_id: right.lesson_id, child_id: right.child_id })}`,
  )
  return (
    <Load of={times}>
      {(list) =>
        list.length === 0 ? (
          <p>
            {t(
              'Učitel teď nenabízí žádný vhodný volný termín. Zkuste to později.',
              'The teacher offers no suitable free time at the moment. Please check later.',
            )}
          </p>
        ) : (
          <ul className="list">
            {list.map((f) => (
              <li key={f.id}>
                <p>
                  <strong>
                    {fmtDate(f.date, lang, true)}, {f.start}–{endTime(f.start, f.duration)}
                  </strong>
                  <br />
                  {f.teacher_name} · {f.building}, {f.room}
                </p>
                <ActionButton
                  kind="primary"
                  confirm={t(
                    `Objednat náhradní hodinu ${fmtDate(f.date, lang)} v ${f.start} pro: ${right.child}?`,
                    `Book the make-up lesson on ${fmtDate(f.date, lang)} at ${f.start} for ${right.child}?`,
                  )}
                  action={async () => {
                    await api.post('school/family/makeups', {
                      child_id: right.child_id,
                      lesson_id: right.lesson_id,
                      free_time_id: f.id,
                    })
                    onBooked()
                  }}
                >
                  {t('Objednat', 'Book')}
                </ActionButton>
              </li>
            ))}
          </ul>
        )
      }
    </Load>
  )
}

export function ParentMakeUp() {
  const { t, lang } = useLang()
  const { portal, reload } = usePortal()
  const booked = portal.lessons.filter((l) => l.kind === 'makeup' && !l.cancelled_by && !hasStarted(l.date, l.start))
  const blocked = portal.family.makeup_blocked

  return (
    <Page
      title={t('Náhradní hodiny', 'Make-up lessons')}
      intro={t(
        'Náhradní hodinu s učitelem dítěte lze objednat nejpozději 24 hodin předem.',
        'You can book a make-up lesson with the child’s own teacher at least 24 hours before it.',
      )}
    >
      {blocked && (
        <Note kind="error">
          {t(
            'Objednávání je pozastaveno, protože máte fakturu více než 30 dní po splatnosti. Po zaplacení se znovu otevře.',
            'Booking is paused because an invoice is more than 30 days overdue. It opens again after you pay.',
          )}
        </Note>
      )}
      {booked.length > 0 && (
        <Card title={t('Objednané', 'Booked')}>
          <ul className="list">
            {booked.map((l) => (
              <li key={l.id}>
                {fmtDate(l.date, lang, true)} {l.start} · {courseName(l.course, lang)} ·{' '}
                {l.students.map((s) => s.name).join(', ')} · {l.teacher_name}, {l.building}, {l.room}
              </li>
            ))}
          </ul>
        </Card>
      )}
      <Card title={t('Za které lekce lze objednat náhradu', 'Lessons you can make up')}>
        {portal.makeup_rights.length === 0 && (
          <p className="muted">{t('Teď žádné.', 'None at the moment.')}</p>
        )}
        <ul className="list">
          {portal.makeup_rights.map((r) => (
            <li key={`${r.lesson_id}-${r.child_id}`}>
              <p>
                <strong>{r.child}</strong> · {courseName(r.course, lang)} · {r.teacher_name}
                <br />
                {t('za lekci', 'for the lesson on')} {fmtDate(r.date, lang, true)} –{' '}
                {r.reason === 'cancelled'
                  ? t('zrušená učitelem nebo školou', 'cancelled by the teacher or the school')
                  : t('omluvená', 'excused')}
              </p>
              {!blocked && (
                <Expand label={t('Ukázat volné termíny', 'Show free times')}>
                  {() => <FreeTimes right={r} onBooked={reload} />}
                </Expand>
              )}
            </li>
          ))}
        </ul>
        <p className="muted">
          {t(
            'Za zrušenou lekci, kterou se nepodaří nahradit do konce pololetí, vrátíme peníze na další faktuře.',
            'If a cancelled lesson is not made up by the end of the term, the money comes back on your next invoice.',
          )}
        </p>
      </Card>
    </Page>
  )
}
