import { useState } from 'react'
import { api } from '../lib/api'
import { courseName, subjectName, today } from '../lib/format'
import { useGet } from '../lib/hooks'
import { useLang } from '../lib/i18n'
import type { Portal, PublicCourses } from '../lib/types'
import { Field, Form, Load, Note } from './ui'

/** The application for a course: on the public website, and for another child or course in the portal. */
export function ApplicationForm({ family, onSent }: { family?: Portal['family']; onSent?: () => void }) {
  const { t, lang } = useLang()
  const courses = useGet<PublicCourses>('school/public/courses')
  const [kind, setKind] = useState<'individual' | 'group'>('individual')
  const [sent, setSent] = useState(false)

  if (sent) {
    return (
      <Note kind="ok">
        <p>
          <strong>{t('Děkujeme, přihlášku jsme přijali.', 'Thank you, we have received your application.')}</strong>
        </p>
        <p>
          {t(
            'Kancelář se vám ozve s pozvánkou na zkušební hodinu zdarma nebo s nabídkou místa.',
            'Our office will contact you with an invitation to a free trial lesson or with an offer of a place.',
          )}
        </p>
        <button type="button" onClick={() => setSent(false)}>
          {t('Poslat další přihlášku', 'Send another application')}
        </button>
      </Note>
    )
  }

  return (
    <Load of={courses}>
      {(data) => (
        <Form
          submit={t('Odeslat přihlášku', 'Send the application')}
          onSubmit={async (v) => {
            const body = {
              parent_name: family ? family.name : v.text('parent_name'),
              email: family ? family.email : v.text('email'),
              phone: family?.phone && family.phone.length >= 5 ? family.phone : v.text('phone'),
              language: lang,
              first_name: v.text('first_name'),
              last_name: v.text('last_name'),
              birth_date: v.text('birth_date'),
              instrument: kind === 'individual' ? v.text('instrument') : null,
              duration: kind === 'individual' ? v.number('duration') : null,
              group_course_id: kind === 'group' ? v.text('group_course_id') : null,
              preferred_times: v.text('preferred_times'),
              experience: v.text('experience'),
            }
            await api.post(family ? 'school/family/applications' : 'school/public/applications', body)
            setSent(true)
            onSent?.()
          }}
        >
          <fieldset>
            <legend>{t('O co máte zájem?', 'What would you like?')}</legend>
            <label className="check">
              <input type="radio" name="kind" checked={kind === 'individual'} onChange={() => setKind('individual')} />
              <span>{t('Individuální lekce na nástroj nebo zpěv', 'Individual instrument or singing lessons')}</span>
            </label>
            <label className="check">
              <input type="radio" name="kind" checked={kind === 'group'} onChange={() => setKind('group')} />
              <span>{t('Skupinový kurz', 'A group course')}</span>
            </label>
          </fieldset>

          {kind === 'individual' ? (
            <div className="row">
              <Field label={t('Nástroj', 'Instrument')}>
                <select name="instrument" required defaultValue="">
                  <option value="" disabled>
                    {t('Vyberte…', 'Choose…')}
                  </option>
                  {data.instruments.map((code) => (
                    <option key={code} value={code}>
                      {subjectName(code, lang)}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label={t('Délka lekce (jednou týdně)', 'Lesson length (once a week)')}>
                <select name="duration" defaultValue="45">
                  {data.durations.map((d) => (
                    <option key={d} value={d}>
                      {d} {t('minut', 'minutes')}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
          ) : (
            <Field label={t('Skupinový kurz', 'Group course')}>
              <select name="group_course_id" required defaultValue="">
                <option value="" disabled>
                  {t('Vyberte…', 'Choose…')}
                </option>
                {data.groups.map((g) => (
                  <option key={g.id} value={g.id}>
                    {courseName({ instrument: null, group: { cs: g.name_cs, en: g.name_en } }, lang)} ({g.age_min}–
                    {g.age_max} {t('let', 'years')}, {g.duration} min)
                  </option>
                ))}
              </select>
            </Field>
          )}

          <fieldset className="form">
            <legend>{t('Žák', 'Student')}</legend>
            <Field label={t('Jméno', 'First name')}>
              <input name="first_name" required maxLength={100} />
            </Field>
            <Field label={t('Příjmení', 'Last name')}>
              <input name="last_name" required maxLength={100} />
            </Field>
            <Field label={t('Datum narození', 'Date of birth')}>
              <input name="birth_date" type="date" required min="1900-01-02" max={today()} />
            </Field>
            <Field label={t('Které dny a časy vám vyhovují?', 'Which days and times suit you?')}>
              <textarea name="preferred_times" maxLength={2000} required />
            </Field>
            <Field
              label={t('Co už žák hraje nebo umí?', 'What does the student already play?')}
              hint={t('Klidně „zatím nic“.', '“Nothing yet” is fine.')}
            >
              <textarea name="experience" maxLength={2000} />
            </Field>
          </fieldset>

          {(!family || family.phone.length < 5) && (
            <fieldset className="form">
              <legend>{t('Kontakt', 'Contact')}</legend>
              {!family && (
                <>
                  <Field
                    label={t('Jméno rodiče (nebo dospělého žáka)', 'Parent’s name (or the adult student’s)')}
                  >
                    <input name="parent_name" required maxLength={200} autoComplete="name" />
                  </Field>
                  <Field label="E-mail">
                    <input name="email" type="email" required maxLength={200} autoComplete="email" />
                  </Field>
                </>
              )}
              <Field label={t('Telefon', 'Phone')}>
                <input name="phone" type="tel" required minLength={5} maxLength={50} autoComplete="tel" />
              </Field>
            </fieldset>
          )}
        </Form>
      )}
    </Load>
  )
}
