import { useState } from 'react'
import { Badge, Expand, Form, Note, Page } from '../../components/ui'
import { api } from '../../lib/api'
import { atLeastDayAhead, courseName, endTime, fmtDate, hasStarted } from '../../lib/format'
import { useLang } from '../../lib/i18n'
import type { Lesson, Student } from '../../lib/types'
import { usePortal } from './context'

/** What an excuse means, said before the parent sends it. */
function useExcuseMeaning() {
  const { t } = useLang()
  return (lesson: Lesson, inTime: boolean): string => {
    const lead = inTime
      ? t('Do začátku zbývá alespoň 24 hodin: omluva je včas a lekce se počítá jako omluvená.', 'The lesson is at least 24 hours away: the excuse is in time and the lesson counts as excused.')
      : t('Do začátku zbývá méně než 24 hodin: lekce se bude počítat jako neomluvená.', 'The lesson is less than 24 hours away: it will count as not excused.')
    let after: string
    if (lesson.kind === 'trial') after = ''
    else if (lesson.course.group) after = t('Skupinové lekce se nenahrazují a peníze se nevracejí.', 'Group lessons have no make-up lessons and no money back.')
    else if (!inTime) after = t('Bez náhradní hodiny a bez vrácení peněz.', 'There is no make-up lesson and no money back.')
    else if (lesson.kind === 'makeup') after = t('Za omluvenou náhradní hodinu už další náhrada není.', 'A make-up lesson that you excuse is not replaced again.')
    else after = t('Můžete mít jednu náhradní hodinu za kurz a pololetí, pokud je volný termín. Peníze se nevracejí.', 'You can have one make-up lesson per course and term, if a free time is there. No money back.')
    return `${lead} ${after}`
  }
}

function Excuse({ lesson, student, onChange }: { lesson: Lesson; student: Student; onChange: () => void }) {
  const { t } = useLang()
  const meaning = useExcuseMeaning()
  return (
    <Expand label={t(`Omluvit: ${student.name}`, `Excuse ${student.name}`)}>
      {() => (
        <>
          <Note kind={atLeastDayAhead(lesson.date, lesson.start) ? 'info' : 'warn'}>
            {meaning(lesson, atLeastDayAhead(lesson.date, lesson.start))}
          </Note>
          <Form
            submit={t('Odeslat omluvu', 'Send the excuse')}
            confirm={t('Omluvu nelze vzít zpět. Odeslat?', 'An excuse cannot be taken back. Send it?')}
            onSubmit={async () => {
              const result = await api.post<{ in_time: boolean }>(`school/family/lessons/${lesson.id}/excuse`, {
                child_id: student.child_id,
              })
              onChange()
              return result.in_time
                ? t('Omluveno včas.', 'Excused in time.')
                : t('Omluva přišla pozdě, lekce se počítá jako neomluvená.', 'The excuse was late; the lesson counts as not excused.')
            }}
          />
        </>
      )}
    </Expand>
  )
}

export function ParentLesson({ lesson, onChange }: { lesson: Lesson; onChange: () => void }) {
  const { t, lang } = useLang()
  const past = hasStarted(lesson.date, lesson.start)
  const marks = {
    attended: t('přítomen', 'attended'),
    excused: t('omluveno', 'excused'),
    not_excused: t('neomluveno', 'not excused'),
  }
  const kinds = {
    regular: '',
    makeup: t('náhradní hodina', 'make-up lesson'),
    moved: t('náhradní termín', 'new date'),
    trial: t('zkušební hodina', 'trial lesson'),
  }
  return (
    <li>
      <strong>
        {fmtDate(lesson.date, lang, true)}, {lesson.start}–{endTime(lesson.start, lesson.duration)}
      </strong>
      <br />
      {courseName(lesson.course, lang)} · {lesson.teacher_name} · {lesson.building}, {lesson.room}{' '}
      {kinds[lesson.kind] && <Badge kind="warn">{kinds[lesson.kind]}</Badge>}{' '}
      {lesson.cancelled_by && (
        <Badge kind="bad">
          {lesson.cancelled_by === 'teacher' ? t('zrušil učitel', 'cancelled by the teacher') : t('zrušila škola', 'cancelled by the school')}
        </Badge>
      )}
      {lesson.cancelled_by && lesson.cancel_reason && <div className="muted">{lesson.cancel_reason}</div>}
      {lesson.students.map((s) => (
        <div key={s.child_id}>
          <span>{s.name}</span>{' '}
          {!lesson.cancelled_by && s.mark && <Badge kind={s.mark === 'attended' ? 'ok' : 'warn'}>{marks[s.mark]}</Badge>}
          {s.note && (
            <div className="pre">
              <span className="muted">{t('Poznámka učitele', 'Teacher’s note')}:</span> {s.note}
            </div>
          )}
          {!past && !lesson.cancelled_by && !lesson.marked && !s.excused && (
            <Excuse lesson={lesson} student={s} onChange={onChange} />
          )}
          {!past && s.excused && !lesson.cancelled_by && (
            <div className="muted">
              {s.excused_in_time ? t('Omluva odeslána včas.', 'Excuse sent in time.') : t('Omluva odeslána pozdě.', 'Excuse sent late.')}
            </div>
          )}
        </div>
      ))}
    </li>
  )
}

export function ParentLessons() {
  const { t } = useLang()
  const { portal, reload } = usePortal()
  const [past, setPast] = useState(false)
  const [child, setChild] = useState('')
  const lessons = portal.lessons
    .filter((l) => hasStarted(l.date, l.start) === past)
    .filter((l) => !child || l.students.some((s) => s.child_id === child))
  if (past) lessons.reverse()

  return (
    <Page title={t('Lekce', 'Lessons')}>
      <div className="toolbar">
        <div className="buttons" role="group" aria-label={t('Které lekce', 'Which lessons')}>
          <button type="button" className={past ? '' : 'primary'} aria-pressed={!past} onClick={() => setPast(false)}>
            {t('Nadcházející', 'Upcoming')}
          </button>
          <button type="button" className={past ? 'primary' : ''} aria-pressed={past} onClick={() => setPast(true)}>
            {t('Proběhlé', 'Past')}
          </button>
        </div>
        {portal.children.length > 1 && (
          <select aria-label={t('Dítě', 'Child')} value={child} onChange={(e) => setChild(e.target.value)}>
            <option value="">{t('Všechny děti', 'All children')}</option>
            {portal.children.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        )}
      </div>
      <div className="card">
        {lessons.length === 0 && <p className="muted">{t('Žádné lekce.', 'No lessons.')}</p>}
        <ul className="list">
          {lessons.map((l) => (
            <ParentLesson key={l.id} lesson={l} onChange={reload} />
          ))}
        </ul>
      </div>
    </Page>
  )
}
