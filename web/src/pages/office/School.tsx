/* Teachers, the school year, buildings and rooms, group courses. */
import { useState } from 'react'
import { AvailabilityEditor } from '../../components/Availability'
import { DateField, DurationSelect } from '../../components/fields'
import { ActionButton, Badge, Card, Check, Expand, Field, Form, Load, Page, Table, type FormValues } from '../../components/ui'
import { api, query } from '../../lib/api'
import { UserError } from '../../lib/errors'
import { GROUP_KINDS, INSTRUMENTS, WEEKDAYS, addDays, courseName, fmtDate, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { Break, Building, Course, GroupCourse, Places, Room, Teacher, Term } from '../../lib/types'
import { WithTerm, termTitle, type TermsData } from './common'

export function Teachers() {
  const teachers = useGet<Teacher[]>('school/office/teachers')
  const places = useGet<Places>('school/office/places')
  const subjects = { ...INSTRUMENTS, ...GROUP_KINDS }
  return (
    <Page title="Učitelé" intro="Nové učitele přidáte v „Účty učitelů“ (objeví se tu během chvilky).">
      <Load of={teachers}>
        {(list) => (
          <>
            {list.map((t) => (
              <Card
                key={t.id}
                title={
                  <>
                    {t.name} {!t.active && <Badge>neaktivní</Badge>}
                  </>
                }
              >
                <p>
                  {t.email} · {t.phone || 'bez telefonu'}
                  <br />
                  Učí: {t.teaches.map((s) => subjects[s]?.cs ?? s).join(', ') || <Badge kind="warn">nezadáno</Badge>}
                </p>
                <div className="buttons">
                  <Expand label="Telefon a předměty">
                    {() => (
                      <Form
                        submit="Uložit"
                        onSubmit={async (v) => {
                          await api.patch(`school/office/teachers/${t.id}`, { phone: v.text('phone'), teaches: v.all('teaches') })
                          teachers.reload()
                          return 'Uloženo.'
                        }}
                      >
                        <Field label="Telefon">
                          <input name="phone" type="tel" defaultValue={t.phone} maxLength={50} />
                        </Field>
                        <fieldset>
                          <legend>Co učí</legend>
                          {Object.entries(subjects).map(([code, name]) => (
                            <Check key={code} name="teaches" value={code} label={name.cs} defaultChecked={t.teaches.includes(code)} />
                          ))}
                        </fieldset>
                      </Form>
                    )}
                  </Expand>
                  <Expand label="Dostupnost">
                    {() => (
                      <Load of={places}>
                        {(p) => (
                          <AvailabilityEditor teacherId={t.id} initial={t.availability} buildings={p.buildings} onSaved={teachers.reload} />
                        )}
                      </Load>
                    )}
                  </Expand>
                </div>
              </Card>
            ))}
          </>
        )}
      </Load>
    </Page>
  )
}

/* ---- school year ---- */

function TermForm({ term, onDone }: { term?: Term; onDone: () => void }) {
  return (
    <Form
      submit={term ? 'Uložit pololetí' : 'Přidat pololetí'}
      onSubmit={async (v) => {
        const body = { school_year: v.text('school_year'), number: v.number('number'), start: v.text('start'), end: v.text('end') }
        if (term) await api.patch(`school/office/terms/${term.id}`, body)
        else await api.post('school/office/terms', body)
        onDone()
        return 'Uloženo.'
      }}
    >
      <Field label="Školní rok" hint="Např. 2026/27">
        <input name="school_year" required pattern="\d{4}/\d{2}" defaultValue={term?.school_year} />
      </Field>
      <Field label="Pololetí">
        <select name="number" defaultValue={term?.number ?? 1}>
          <option value="1">1.</option>
          <option value="2">2.</option>
        </select>
      </Field>
      <DateField name="start" label="Začátek" defaultValue={term?.start} />
      <DateField name="end" label="Konec" defaultValue={term?.end} />
    </Form>
  )
}

interface ContinuationRow {
  id: string
  child: string
  family_id: string
  course: Course
  teacher_name: string
  weekday: number
  start: string
  deadline: string
  status: string
  unpaid: boolean
}

const CONTINUATION: Record<string, string> = {
  pending: 'čeká na odpověď',
  confirmed: 'pokračuje',
  declined: 'nepokračuje',
  expired: 'neodpověděli včas',
}

function Continuations({ term }: { term: Term }) {
  const rows = useGet<ContinuationRow[]>(`school/office/continuations${query({ term_id: term.id })}`)
  return (
    <>
      {term.start > today() ? (
        <Form
          submit="Zeptat se všech současných žáků"
          confirm="Rozeslat rodičům dotaz, zda pokračují?"
          onSubmit={async (v) => {
            const result = await api.post<{ asked: number }>(`school/office/terms/${term.id}/continuations`, {
              deadline: v.text('deadline'),
            })
            rows.reload()
            return `Nově dotázaných zápisů: ${result.asked}.`
          }}
        >
          <DateField name="deadline" label="Odpovědět do" min={today()} max={addDays(term.start, -1)} />
        </Form>
      ) : (
        <p className="muted">Dotazy lze rozeslat jen pro pololetí, které ještě nezačalo.</p>
      )}
      <Load of={rows}>
        {(list) => (
          <>
            <p>
              {Object.entries(CONTINUATION)
                .map(([key, name]) => `${name}: ${list.filter((c) => c.status === key).length}`)
                .join(' · ')}
            </p>
            {list.some((c) => c.unpaid) && (
              <p className="muted">
                Nezaplacená faktura = 30 a více dní po splatnosti. Dokud ji rodina nezaplatí, nelze potvrdit pokračování
                ani nabídnout místo v pololetí, které ještě nezačalo.
              </p>
            )}
            <Table head={['Žák', 'Kurz', 'Čas a učitel', 'Do', 'Odpověď']} empty="Zatím žádné dotazy.">
              {list.map((c) => (
                <tr key={c.id}>
                  <td>{c.child}</td>
                  <td>{courseName(c.course, 'cs')}</td>
                  <td>
                    {WEEKDAYS.cs[c.weekday]} {c.start}, {c.teacher_name}
                  </td>
                  <td>{fmtDate(c.deadline, 'cs')}</td>
                  <td>
                    {CONTINUATION[c.status] ?? c.status}{' '}
                    {c.unpaid && <Badge kind="bad">nezaplacená faktura</Badge>}
                    {c.status === 'pending' && c.deadline >= today() && (
                      <div className="buttons">
                        {(c.unpaid ? (['decline'] as const) : (['confirm', 'decline'] as const)).map((answer) => (
                          <ActionButton
                            key={answer}
                            confirm={`Zapsat odpověď za rodiče: ${c.child} ${answer === 'confirm' ? 'pokračuje' : 'nepokračuje'}?`}
                            action={async () => {
                              await api.post(`school/office/continuations/${c.id}/${answer}`)
                              rows.reload()
                            }}
                          >
                            {answer === 'confirm' ? 'Pokračuje' : 'Nepokračuje'}
                          </ActionButton>
                        ))}
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
          </>
        )}
      </Load>
    </>
  )
}

function Breaks({ data, onChange }: { data: TermsData; onChange: () => void }) {
  return (
    <>
      <Table head={['Školní rok', 'Název', 'Od', 'Do', '']} empty="Žádné prázdniny.">
        {data.breaks.map((b: Break) => (
          <tr key={b.id}>
            <td>{b.school_year}</td>
            <td>{b.name}</td>
            <td>{fmtDate(b.start, 'cs')}</td>
            <td>{fmtDate(b.end, 'cs')}</td>
            <td>
              <ActionButton
                kind="danger"
                confirm={`Smazat prázdniny „${b.name}“? Lekce v těch dnech se doplní.`}
                action={async () => {
                  await api.delete(`school/office/breaks/${b.id}`)
                  onChange()
                }}
              >
                Smazat
              </ActionButton>
            </td>
          </tr>
        ))}
      </Table>
      <Expand label="Přidat prázdniny">
        {() => (
          <Form
            submit="Přidat"
            reset
            onSubmit={async (v) => {
              await api.post('school/office/breaks', {
                school_year: v.text('school_year'),
                name: v.text('name'),
                start: v.text('start'),
                end: v.text('end'),
              })
              onChange()
              return 'Přidáno, lekce v těchto dnech byly zrušeny z rozvrhu.'
            }}
          >
            <Field label="Školní rok">
              <input name="school_year" required pattern="\d{4}/\d{2}" defaultValue={data.terms.at(-1)?.school_year} />
            </Field>
            <Field label="Název">
              <input name="name" required maxLength={100} />
            </Field>
            <DateField name="start" label="Od" />
            <DateField name="end" label="Do (včetně)" />
          </Form>
        )}
      </Expand>
    </>
  )
}

export function SchoolYear() {
  const data = useGet<TermsData>('school/office/terms')
  return (
    <Page title="Školní rok" intro="Státní svátky systém zná sám.">
      <Load of={data}>
        {(d) => (
          <>
            <Card title="Pololetí">
              <ul className="list">
                {d.terms.map((t) => (
                  <li key={t.id}>
                    <p>
                      {termTitle(t)}: {fmtDate(t.start, 'cs')} – {fmtDate(t.end, 'cs')}
                    </p>
                    <Expand label="Upravit">{() => <TermForm term={t} onDone={data.reload} />}</Expand>
                  </li>
                ))}
              </ul>
              <Expand label="Přidat pololetí">{() => <TermForm onDone={data.reload} />}</Expand>
            </Card>
            <Card title="Prázdniny">
              <Breaks data={d} onChange={data.reload} />
            </Card>
          </>
        )}
      </Load>
      <Card title="Pokračování v dalším pololetí">
        <WithTerm>{(term) => <Continuations term={term} />}</WithTerm>
      </Card>
    </Page>
  )
}

/* ---- places ---- */

function BuildingForm({ building, onDone }: { building?: Building; onDone: () => void }) {
  const [hours, setHours] = useState(() =>
    WEEKDAYS.cs.map((_, i) => ({
      open: Boolean(building?.hours[String(i)]),
      from: building?.hours[String(i)]?.[0] ?? '13:00',
      to: building?.hours[String(i)]?.[1] ?? '20:00',
    })),
  )
  const change = (i: number, patch: Partial<(typeof hours)[number]>) =>
    setHours(hours.map((h, n) => (n === i ? { ...h, ...patch } : h)))
  return (
    <Form
      submit="Uložit budovu"
      onSubmit={async (v) => {
        if (hours.some((h) => h.open && h.from >= h.to)) throw new UserError('Neuloženo: otevírací doba musí začínat dřív, než končí.')
        const body = {
          name: v.text('name'),
          hours: Object.fromEntries(hours.flatMap((h, i) => (h.open ? [[String(i), [h.from, h.to]]] : []))),
        }
        if (building) await api.patch(`school/office/buildings/${building.id}`, body)
        else await api.post('school/office/buildings', body)
        onDone()
        return 'Uloženo.'
      }}
    >
      <Field label="Název">
        <input name="name" required maxLength={100} defaultValue={building?.name} />
      </Field>
      <fieldset>
        <legend>Otevírací doba</legend>
        {hours.map((h, i) => (
          <div className="row" key={i}>
            <Check label={WEEKDAYS.cs[i]!} checked={h.open} onChange={(e) => change(i, { open: e.target.checked })} />
            {h.open && (
              <>
                <input aria-label={`${WEEKDAYS.cs[i]} od`} type="time" step={300} required value={h.from} onChange={(e) => change(i, { from: e.target.value })} />
                <input aria-label={`${WEEKDAYS.cs[i]} do`} type="time" step={300} required value={h.to} onChange={(e) => change(i, { to: e.target.value })} />
              </>
            )}
          </div>
        ))}
      </fieldset>
    </Form>
  )
}

function RoomForm({ room, buildings, onDone }: { room?: Room; buildings: Building[]; onDone: () => void }) {
  return (
    <Form
      submit="Uložit učebnu"
      onSubmit={async (v) => {
        const body = {
          building_id: v.text('building_id'),
          name: v.text('name'),
          capacity: v.number('capacity'),
          has_piano: v.checked('has_piano') || v.checked('grand_piano'),
          grand_piano: v.checked('grand_piano'),
          drum_room: v.checked('drum_room'),
          is_hall: v.checked('is_hall'),
        }
        if (room) await api.patch(`school/office/rooms/${room.id}`, body)
        else await api.post('school/office/rooms', body)
        onDone()
        return 'Uloženo.'
      }}
    >
      <Field label="Budova">
        <select name="building_id" defaultValue={room?.building_id}>
          {buildings.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Název">
        <input name="name" required maxLength={100} defaultValue={room?.name} />
      </Field>
      <Field label="Kapacita (lidí)">
        <input name="capacity" type="number" required min={1} max={500} defaultValue={room?.capacity ?? 4} />
      </Field>
      <Check name="has_piano" label="má klavír" defaultChecked={room?.has_piano} />
      <Check name="grand_piano" label="křídlo" defaultChecked={room?.grand_piano} />
      <Check name="drum_room" label="bubenická učebna" defaultChecked={room?.drum_room} />
      <Check name="is_hall" label="sál (koncerty)" defaultChecked={room?.is_hall} />
    </Form>
  )
}

export function PlacesPage() {
  const places = useGet<Places>('school/office/places')
  return (
    <Page title="Budovy a učebny">
      <Load of={places}>
        {(p) => (
          <>
            {p.buildings.map((b) => (
              <Card key={b.id} title={b.name}>
                <p>
                  {Object.entries(b.hours)
                    .map(([d, [a, z]]) => `${WEEKDAYS.cs[Number(d)]} ${a}–${z}`)
                    .join(', ') || 'bez otevírací doby'}
                </p>
                <Expand label="Upravit budovu">{() => <BuildingForm building={b} onDone={places.reload} />}</Expand>
                <ul className="list">
                  {p.rooms
                    .filter((r) => r.building_id === b.id)
                    .map((r) => (
                      <li key={r.id}>
                        <p>
                          <strong>{r.name}</strong> · {r.capacity} míst
                          {r.grand_piano ? ' · křídlo' : r.has_piano ? ' · klavír' : ''}
                          {r.drum_room ? ' · bicí' : ''}
                          {r.is_hall ? ' · sál' : ''}
                        </p>
                        <Expand label="Upravit">{() => <RoomForm room={r} buildings={p.buildings} onDone={places.reload} />}</Expand>
                      </li>
                    ))}
                </ul>
              </Card>
            ))}
            <div className="buttons">
              <Expand label="Přidat budovu">{() => <BuildingForm onDone={places.reload} />}</Expand>
              {p.buildings.length > 0 && (
                <Expand label="Přidat učebnu">{() => <RoomForm buildings={p.buildings} onDone={places.reload} />}</Expand>
              )}
            </div>
          </>
        )}
      </Load>
    </Page>
  )
}

/* ---- group courses ---- */

function CourseForm({ course, onDone }: { course?: GroupCourse; onDone: () => void }) {
  const body = (v: FormValues) => ({
    name_cs: v.text('name_cs'),
    name_en: v.text('name_en'),
    kind: v.text('kind'),
    duration: v.number('duration'),
    capacity: v.number('capacity'),
    age_min: v.number('age_min'),
    age_max: v.number('age_max'),
    active: v.checked('active'),
  })
  return (
    <Form
      submit="Uložit kurz"
      onSubmit={async (v) => {
        if (course) await api.patch(`school/office/group-courses/${course.id}`, body(v))
        else await api.post('school/office/group-courses', body(v))
        onDone()
        return 'Uloženo.'
      }}
    >
      <Field label="Název česky">
        <input name="name_cs" required maxLength={100} defaultValue={course?.name_cs} />
      </Field>
      <Field label="Název anglicky">
        <input name="name_en" required maxLength={100} defaultValue={course?.name_en} lang="en" />
      </Field>
      <Field label="Druh">
        <select name="kind" defaultValue={course?.kind ?? 'theory'}>
          {Object.entries(GROUP_KINDS).map(([k, n]) => (
            <option key={k} value={k}>
              {n.cs}
            </option>
          ))}
        </select>
      </Field>
      <DurationSelect defaultValue={course?.duration} />
      <Field label="Nejvýše žáků">
        <input name="capacity" type="number" required min={1} max={100} defaultValue={course?.capacity ?? 10} />
      </Field>
      <Field label="Věk od">
        <input name="age_min" type="number" required min={0} max={120} defaultValue={course?.age_min ?? 6} />
      </Field>
      <Field label="Věk do">
        <input name="age_max" type="number" required min={0} max={120} defaultValue={course?.age_max ?? 99} />
      </Field>
      <Check name="active" label="nabízíme (je v přihlášce)" defaultChecked={course?.active ?? true} />
    </Form>
  )
}

export function Courses() {
  const courses = useGet<GroupCourse[]>('school/office/group-courses')
  return (
    <Page title="Skupinové kurzy">
      <Load of={courses}>
        {(list) => (
          <div className="card">
            <ul className="list">
              {list.map((c) => (
                <li key={c.id}>
                  <p>
                    <strong>{c.name_cs}</strong> ({c.name_en}) {!c.active && <Badge>nenabízíme</Badge>}
                    <br />
                    {GROUP_KINDS[c.kind]?.cs} · {c.duration} min · až {c.capacity} žáků · {c.age_min}–{c.age_max} let
                  </p>
                  <Expand label="Upravit">{() => <CourseForm course={c} onDone={courses.reload} />}</Expand>
                </li>
              ))}
            </ul>
            <Expand label="Přidat kurz" kind="primary">
              {() => <CourseForm onDone={courses.reload} />}
            </Expand>
          </div>
        )}
      </Load>
    </Page>
  )
}
