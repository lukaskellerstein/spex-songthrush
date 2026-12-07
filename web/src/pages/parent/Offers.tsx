import { ApplicationForm } from '../../components/ApplicationForm'
import { ActionButton, Card, Expand, Note, Page } from '../../components/ui'
import { api } from '../../lib/api'
import { APPLICATION_STATUS, WEEKDAYS, courseName, fmtDate, termName } from '../../lib/format'
import { useLang } from '../../lib/i18n'
import { usePortal } from './context'

export function ParentOffers() {
  const { t, lang } = useLang()
  const { portal, reload } = usePortal()

  const answer = (path: string) => async () => {
    await api.post(path)
    reload()
  }

  return (
    <Page title={t('Nabídky a přihlášky', 'Offers and applications')}>
      <Card title={t('Nabídnutá místa', 'Offered places')}>
        {portal.offers.length === 0 && <p className="muted">{t('Žádná nabídka nečeká.', 'No offer is waiting.')}</p>}
        <ul className="list">
          {portal.offers.map((o) => (
            <li key={o.id}>
              <p>
                <strong>
                  {o.child}: {courseName(o.course, lang, true)}
                </strong>
                <br />
                {t('každý týden', 'every week')}: {WEEKDAYS[lang][o.weekday]} {o.start}
                <br />
                {o.teacher_name} · {o.building}, {o.room}
                <br />
                {t('od', 'from')} {fmtDate(o.start_date, lang)}
              </p>
              <div className="buttons">
                <ActionButton
                  kind="primary"
                  confirm={t('Přijmout toto místo?', 'Accept this place?')}
                  action={answer(`school/family/offers/${o.id}/accept`)}
                >
                  {t('Přijmout', 'Accept')}
                </ActionButton>
                <ActionButton
                  kind="danger"
                  confirm={t('Opravdu místo odmítnout?', 'Really decline this place?')}
                  action={answer(`school/family/offers/${o.id}/decline`)}
                >
                  {t('Odmítnout', 'Decline')}
                </ActionButton>
              </div>
            </li>
          ))}
        </ul>
      </Card>

      <Card title={t('Pokračování v dalším pololetí', 'Continuing next term')}>
        {portal.family.makeup_blocked && portal.continuations.some((c) => c.open) && (
          <Note kind="error">
            {t(
              'Máte fakturu po splatnosti. Potvrdit pokračování lze až po jejím zaplacení, nejpozději do uvedeného termínu.',
              'You have an overdue invoice. You can confirm only after it is paid, and no later than the date shown.',
            )}
          </Note>
        )}
        {portal.continuations.length === 0 && (
          <p className="muted">{t('Nic k potvrzení.', 'Nothing to confirm.')}</p>
        )}
        <ul className="list">
          {portal.continuations.map((c) => (
            <li key={c.id}>
              <p>
                <strong>
                  {c.child}: {courseName(c.course, lang)}
                </strong>
                <br />
                {termName(c.term.school_year, c.term.number, lang)} · {WEEKDAYS[lang][c.weekday]} {c.start} ·{' '}
                {c.teacher_name}
                <br />
                {t('Odpovězte do', 'Answer by')} <strong>{fmtDate(c.deadline, lang)}</strong>.{' '}
                {t(
                  'Kdo potvrdí včas, má stejný čas i učitele. Po tomto dni místo nabídneme dalším.',
                  'If you confirm in time you keep the same time and teacher. After that day the place goes to the waiting list.',
                )}
              </p>
              {c.open ? (
                <div className="buttons">
                  {!portal.family.makeup_blocked && (
                    <ActionButton
                      kind="primary"
                      confirm={t('Potvrdit, že pokračujete?', 'Confirm that you go on?')}
                      action={answer(`school/family/continuations/${c.id}/confirm`)}
                    >
                      {t('Pokračujeme', 'We go on')}
                    </ActionButton>
                  )}
                  <ActionButton
                    kind="danger"
                    confirm={t('Opravdu nepokračovat? Místo uvolníme.', 'Really stop? The place will be given up.')}
                    action={answer(`school/family/continuations/${c.id}/decline`)}
                  >
                    {t('Nepokračujeme', 'We stop')}
                  </ActionButton>
                </div>
              ) : (
                <p className="muted">{t('Termín už uplynul.', 'The deadline has passed.')}</p>
              )}
            </li>
          ))}
        </ul>
      </Card>

      <Card title={t('Vaše přihlášky', 'Your applications')}>
        {portal.applications.length === 0 && <p className="muted">{t('Žádné.', 'None.')}</p>}
        <ul className="list">
          {portal.applications.map((a) => (
            <li key={a.id}>
              {a.child}: {courseName(a.course, lang)} –{' '}
              {APPLICATION_STATUS[a.status]?.[lang] ?? t('zpracovává se', 'in progress')}
            </li>
          ))}
        </ul>
        <Expand label={t('Přihlásit další dítě nebo kurz', 'Apply for another child or course')} kind="primary">
          {() => <ApplicationForm family={portal.family} onSent={reload} />}
        </Expand>
      </Card>
    </Page>
  )
}
