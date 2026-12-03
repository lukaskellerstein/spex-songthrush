import { Link } from 'react-router-dom'
import { Card, Note, Page } from '../../components/ui'
import { WEEKDAYS, courseName, endTime, fmtDate, hasStarted, termName } from '../../lib/format'
import { useLang } from '../../lib/i18n'
import { usePortal } from './context'
import { ParentLesson } from './Lessons'

export function ParentHome() {
  const { t, lang } = useLang()
  const { portal, reload } = usePortal()
  const open = portal.continuations.filter((c) => c.open)
  const next = portal.lessons.filter((l) => !hasStarted(l.date, l.start)).slice(0, 3)

  return (
    <Page title={t(`Dobrý den, ${portal.family.name}`, `Hello, ${portal.family.name}`)}>
      {portal.offers.length > 0 && (
        <Note kind="warn">
          {t('Nabízíme vám místo.', 'We are offering you a place.')}{' '}
          <Link to="/portal/offers">{t('Odpovědět', 'Answer')}</Link>
        </Note>
      )}
      {open.length > 0 && (
        <Note kind="warn">
          {t(
            `Potvrďte prosím do ${fmtDate(open[0]!.deadline, lang)}, zda pokračujete v dalším pololetí.`,
            `Please confirm by ${fmtDate(open[0]!.deadline, lang)} whether you continue next term.`,
          )}{' '}
          <Link to="/portal/offers">{t('Potvrdit', 'Confirm')}</Link>
        </Note>
      )}
      {portal.makeup_rights.length > 0 && (
        <Note>
          {t('Máte nárok na náhradní hodinu.', 'You can book a make-up lesson.')}{' '}
          <Link to="/portal/makeup">{t('Vybrat termín', 'Choose a time')}</Link>
        </Note>
      )}

      {portal.children.map((child) => {
        const weekly = portal.enrolments.filter((e) => e.child_id === child.id)
        return (
          <Card key={child.id} title={child.name}>
            {weekly.length === 0 ? (
              <p className="muted">{t('Zatím žádné pravidelné lekce.', 'No weekly lessons yet.')}</p>
            ) : (
              <ul className="list">
                {weekly.map((e) => (
                  <li key={e.id}>
                    <strong>{courseName(e.course, lang, true)}</strong>
                    <br />
                    {t('každý týden', 'every week')}: {WEEKDAYS[lang][e.weekday]} {e.start}–{endTime(e.start, e.duration)}
                    <br />
                    {e.teacher_name} · {e.building}, {e.room}
                    <br />
                    <span className="muted">
                      {termName(e.term.school_year, e.term.number, lang)}, {t('od', 'from')} {fmtDate(e.from, lang)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        )
      })}

      <Card title={t('Nejbližší lekce', 'Next lessons')}>
        {next.length === 0 && <p className="muted">{t('Nic naplánováno.', 'Nothing planned.')}</p>}
        <ul className="list">
          {next.map((l) => (
            <ParentLesson key={l.id} lesson={l} onChange={reload} />
          ))}
        </ul>
        <Link to="/portal/lessons">{t('Všechny lekce', 'All lessons')}</Link>
      </Card>
      <p>
        <Link to="/portal/offers">{t('Přihlásit další dítě nebo kurz', 'Apply for another child or course')}</Link>
      </p>
    </Page>
  )
}
