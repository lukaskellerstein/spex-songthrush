import { courseName, endTime, fmtDate } from '../lib/format'
import type { Lesson } from '../lib/types'
import { markName } from './MarkForm'
import { Badge } from './ui'

export const KINDS: Record<Lesson['kind'], string> = {
  regular: '',
  makeup: 'náhradní hodina',
  moved: 'přesunutá lekce',
  trial: 'zkušební hodina',
}

export function LessonState({ lesson }: { lesson: Lesson }) {
  if (lesson.cancelled_by) {
    return (
      <Badge kind="bad">
        zrušena {lesson.cancelled_by === 'teacher' ? 'učitelem' : 'školou'}
        {lesson.cancel_reason ? `: ${lesson.cancel_reason}` : ''}
      </Badge>
    )
  }
  return lesson.marked ? <Badge kind="ok">zapsána</Badge> : <Badge>nezapsána</Badge>
}

/** One lesson as teachers and the office see it. */
export function LessonSummary({ lesson, date, teacher }: { lesson: Lesson; date?: boolean; teacher?: boolean }) {
  return (
    <div>
      <p>
        <strong>
          {date && `${fmtDate(lesson.date, 'cs', true)}, `}
          {lesson.start}–{endTime(lesson.start, lesson.duration)}
        </strong>{' '}
        {courseName(lesson.course, 'cs')} · {lesson.building}, {lesson.room}
        {teacher && ` · ${lesson.teacher_name}`} {KINDS[lesson.kind] && <Badge kind="warn">{KINDS[lesson.kind]}</Badge>}{' '}
        <LessonState lesson={lesson} />
      </p>
      <ul>
        {lesson.students.map((s) => (
          <li key={s.child_id}>
            {s.name}
            {s.mark && ` – ${markName(s.mark)}`}
            {s.excused && !lesson.marked && ` (omluven rodiči ${s.excused_in_time ? 'včas' : 'pozdě'})`}
            {s.parent && (
              <span className="muted">
                {' '}
                · {s.parent}: {s.phone && <a href={`tel:${s.phone}`}>{s.phone}</a>}{' '}
                <a href={`mailto:${s.email}`}>{s.email}</a>
              </span>
            )}
            {s.note && <div className="muted pre">Poznámka: {s.note}</div>}
          </li>
        ))}
      </ul>
    </div>
  )
}
