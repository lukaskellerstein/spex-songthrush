import { api } from '../lib/api'
import { hasStarted } from '../lib/format'
import type { Lesson, Mark } from '../lib/types'
import { Field, Form, Note } from './ui'

export const MARKS: [Mark, string][] = [
  ['attended', 'přítomen'],
  ['excused', 'omluven'],
  ['not_excused', 'neomluven'],
]
export const markName = (mark: Mark | null) => MARKS.find(([m]) => m === mark)?.[1] ?? 'nezapsáno'

/** The attendance book of one lesson (Czech only: teachers and office). */
export function MarkForm({ lesson, onDone }: { lesson: Lesson; onDone: () => void }) {
  const started = hasStarted(lesson.date, lesson.start)

  async function save(cancelled: boolean, marks: { child_id: string; mark: Mark | null; note: string }[]) {
    await api.post(`school/lessons/${lesson.id}/mark`, { cancelled, marks })
    onDone()
    return 'Uloženo.'
  }

  if (lesson.cancelled_by) return <Note>Lekce je zrušená, docházka se nezapisuje.</Note>

  return (
    <>
      {started ? (
        <Form
          submit="Uložit docházku"
          onSubmit={(v) =>
            save(
              false,
              lesson.students.map((s) => ({
                child_id: s.child_id,
                mark: (v.text(`mark-${s.child_id}`) || null) as Mark | null,
                note: v.text(`note-${s.child_id}`),
              })),
            )
          }
        >
          {lesson.students.length === 0 && <p>V lekci nejsou žádní žáci. Uložením potvrdíte, že proběhla.</p>}
          {lesson.students.map((s) => {
            // A parent's excuse decides: only "attended" or what follows from the excuse.
            const fromExcuse: Mark = s.excused_in_time ? 'excused' : 'not_excused'
            const allowed = s.excused ? MARKS.filter(([m]) => m === 'attended' || m === fromExcuse) : MARKS
            return (
              <fieldset key={s.child_id} className="form">
                <legend>
                  {s.name}
                  {s.trial ? ' (zkušební hodina)' : ''}
                </legend>
                {s.excused && (
                  <Note kind="warn">
                    Rodiče omluvili {s.excused_in_time ? 'včas (počítá se jako omluven)' : 'pozdě (počítá se jako neomluven)'}.
                  </Note>
                )}
                <div className="row" role="radiogroup" aria-label={`Docházka: ${s.name}`}>
                  {allowed.map(([value, label]) => (
                    <label key={value} className="check">
                      <input
                        type="radio"
                        name={`mark-${s.child_id}`}
                        value={value}
                        required
                        defaultChecked={(s.mark ?? (s.excused ? fromExcuse : null)) === value}
                      />
                      <span>{label}</span>
                    </label>
                  ))}
                </div>
                <Field label="Poznámka / domácí úkol (uvidí rodiče)">
                  <textarea name={`note-${s.child_id}`} defaultValue={s.note} maxLength={2000} />
                </Field>
              </fieldset>
            )
          })}
        </Form>
      ) : (
        <Note>Docházku lze zapsat po začátku lekce.</Note>
      )}
      <h3>Lekce se nekonala kvůli učiteli</h3>
      <Form
        submit="Zrušeno učitelem"
        confirm="Opravdu zrušit celou lekci jako zrušenou učitelem? Rodiče dostanou zprávu."
        onSubmit={() =>
          save(
            true,
            lesson.students.map((s) => ({ child_id: s.child_id, mark: null, note: s.note })),
          )
        }
      />
    </>
  )
}
