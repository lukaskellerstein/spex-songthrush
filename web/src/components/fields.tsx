/* Pickers used all over the office (Czech only). */
import { WEEKDAYS, subjectName } from '../lib/format'
import type { Room, Teacher } from '../lib/types'
import { Field } from './ui'

export function TeacherSelect({
  teachers,
  name = 'teacher_id',
  teaches,
  defaultValue = '',
  label = 'Učitel',
}: {
  teachers: Teacher[]
  name?: string
  /** An instrument or a kind of group course: only teachers who teach it. */
  teaches?: string
  defaultValue?: string
  label?: string
}) {
  const list = teachers.filter((t) => t.id === defaultValue || (t.active && (!teaches || t.teaches.includes(teaches))))
  return (
    <Field label={label} hint={teaches ? `Jen ti, kdo učí: ${subjectName(teaches, 'cs')}` : undefined}>
      <select name={name} required defaultValue={defaultValue}>
        <option value="" disabled>
          Vyberte…
        </option>
        {list.map((t) => (
          <option key={t.id} value={t.id}>
            {t.name}
          </option>
        ))}
      </select>
    </Field>
  )
}

export const roomName = (room: Room) => {
  const extras = [
    room.grand_piano ? 'křídlo' : room.has_piano ? 'klavír' : null,
    room.drum_room ? 'bicí' : null,
    room.is_hall ? 'sál' : null,
    `${room.capacity} míst`,
  ].filter(Boolean)
  return `${room.building}, ${room.name} (${extras.join(', ')})`
}

export function RoomSelect({ rooms, defaultValue = '' }: { rooms: Room[]; defaultValue?: string }) {
  return (
    <Field label="Učebna">
      <select name="room_id" required defaultValue={defaultValue}>
        <option value="" disabled>
          Vyberte…
        </option>
        {rooms.map((r) => (
          <option key={r.id} value={r.id}>
            {roomName(r)}
          </option>
        ))}
      </select>
    </Field>
  )
}

export function WeekdaySelect({ defaultValue = 0 }: { defaultValue?: number }) {
  return (
    <Field label="Den v týdnu">
      <select name="weekday" defaultValue={defaultValue}>
        {WEEKDAYS.cs.map((name, i) => (
          <option key={i} value={i}>
            {name}
          </option>
        ))}
      </select>
    </Field>
  )
}

export function TimeField({ name = 'start', label = 'Začátek', defaultValue }: { name?: string; label?: string; defaultValue?: string }) {
  return (
    <Field label={label}>
      <input name={name} type="time" step={300} required defaultValue={defaultValue} />
    </Field>
  )
}

export function DateField({
  name,
  label,
  defaultValue,
  min,
  max,
}: {
  name: string
  label: string
  defaultValue?: string
  min?: string
  max?: string
}) {
  return (
    <Field label={label}>
      <input name={name} type="date" required defaultValue={defaultValue} min={min} max={max} />
    </Field>
  )
}

export function DurationSelect({ defaultValue = 45 }: { defaultValue?: number }) {
  return (
    <Field label="Délka">
      <select name="duration" defaultValue={defaultValue}>
        {[30, 45, 60].map((d) => (
          <option key={d} value={d}>
            {d} minut
          </option>
        ))}
      </select>
    </Field>
  )
}
