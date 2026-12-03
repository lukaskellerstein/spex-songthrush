import { useState } from 'react'
import { api } from '../lib/api'
import { WEEKDAYS } from '../lib/format'
import type { Availability, Building } from '../lib/types'
import { Form } from './ui'

/** When a teacher can teach, for each building (teacher and office). */
export function AvailabilityEditor({
  teacherId,
  initial,
  buildings,
  onSaved,
}: {
  teacherId: string
  initial: Availability[]
  buildings: Building[]
  onSaved?: () => void
}) {
  const [rows, setRows] = useState(() => initial.map((row, key) => ({ ...row, key })))
  const [next, setNext] = useState(initial.length)
  const change = (key: number, patch: Partial<Availability>) =>
    setRows((old) => old.map((row) => (row.key === key ? { ...row, ...patch } : row)))

  return (
    <Form
      submit="Uložit dostupnost"
      className="form"
      onSubmit={async () => {
        await api.put(
          `school/teachers/${teacherId}/availability`,
          rows.map(({ building_id, weekday, start, end }) => ({ building_id, weekday, start, end })),
        )
        onSaved?.()
        return 'Dostupnost uložena. Už naplánované lekce zůstávají.'
      }}
      secondary={
        <button
          type="button"
          disabled={!buildings.length}
          onClick={() => {
            setRows([...rows, { key: next, building_id: buildings[0]!.id, weekday: 0, start: '14:00', end: '18:00' }])
            setNext(next + 1)
          }}
        >
          Přidat čas
        </button>
      }
    >
      {rows.length === 0 && <p className="muted">Zatím žádné časy.</p>}
      {rows.map((row, i) => (
        <div className="row" key={row.key} role="group" aria-label={`Čas ${i + 1}`}>
          <select aria-label="Budova" value={row.building_id} onChange={(e) => change(row.key, { building_id: e.target.value })}>
            {buildings.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>
          <select aria-label="Den" value={row.weekday} onChange={(e) => change(row.key, { weekday: Number(e.target.value) })}>
            {WEEKDAYS.cs.map((name, day) => (
              <option key={day} value={day}>
                {name}
              </option>
            ))}
          </select>
          <input aria-label="Od" type="time" step={300} required value={row.start} onChange={(e) => change(row.key, { start: e.target.value })} />
          <input aria-label="Do" type="time" step={300} required value={row.end} onChange={(e) => change(row.key, { end: e.target.value })} />
          <button type="button" className="danger" onClick={() => setRows(rows.filter((r) => r.key !== row.key))}>
            Odebrat
          </button>
        </div>
      ))}
    </Form>
  )
}
