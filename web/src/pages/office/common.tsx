import { useState } from 'react'
import { Field, Load } from '../../components/ui'
import { termName, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { Break, Places, Teacher, Term } from '../../lib/types'

export interface TermsData {
  terms: Term[]
  breaks: Break[]
}

export const currentTerm = <T extends Term>(terms: T[]) => terms.find((t) => t.end >= today()) ?? terms.at(-1)

export const termTitle = (t: Term) => termName(t.school_year, t.number, 'cs')

/** Choose a term; starts with the running (or next) one. */
export function WithTerm({ children }: { children: (term: Term, data: TermsData) => React.ReactNode }) {
  const terms = useGet<TermsData>('school/office/terms')
  const [chosen, setChosen] = useState('')
  return (
    <Load of={terms}>
      {(data) => {
        const term = data.terms.find((t) => t.id === chosen) ?? currentTerm(data.terms)
        if (!term) return <p>Zatím není zadané žádné pololetí (Školní rok).</p>
        return (
          <>
            <div className="toolbar">
              <Field label="Pololetí">
                <select value={term.id} onChange={(e) => setChosen(e.target.value)}>
                  {data.terms.map((t) => (
                    <option key={t.id} value={t.id}>
                      {termTitle(t)}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
            <div key={term.id}>{children(term, data)}</div>
          </>
        )
      }}
    </Load>
  )
}

/** Teachers and rooms, needed by most planning forms. */
export function WithStaff({ children }: { children: (teachers: Teacher[], places: Places) => React.ReactNode }) {
  const teachers = useGet<Teacher[]>('school/office/teachers')
  const places = useGet<Places>('school/office/places')
  return (
    <Load of={teachers}>
      {(list) => <Load of={places}>{(p) => <>{children(list, p)}</>}</Load>}
    </Load>
  )
}
