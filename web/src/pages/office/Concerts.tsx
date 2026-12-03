import { useState } from 'react'
import { DateField, TeacherSelect, TimeField } from '../../components/fields'
import { LessonSummary } from '../../components/LessonSummary'
import { ActionButton, Badge, Card, Expand, Field, Form, Load, Page } from '../../components/ui'
import { api } from '../../lib/api'
import { endTime, fmtDate, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { FamilyRow, Lesson, Place, Teacher } from '../../lib/types'

interface Concert extends Place {
  id: string
  title: string
  date: string
  start: string
  duration: number
  booked: boolean
  program: { child_id: string; child: string; teacher_id: string; teacher: string; piece: string; photo_consent: boolean }[]
  clashing: Lesson[]
}

type Item = { child_id: string; teacher_id: string; piece: string }

function Program({
  concert,
  families,
  teachers,
  onDone,
}: {
  concert: Concert
  families: FamilyRow[]
  teachers: Teacher[]
  onDone: () => void
}) {
  const [items, setItems] = useState(() =>
    concert.program.map((p, key) => ({ key, child_id: p.child_id, teacher_id: p.teacher_id, piece: p.piece })),
  )
  const [next, setNext] = useState(concert.program.length)
  const children = families
    .flatMap((f) => f.children.map((c) => ({ ...c, parent: f.name, left: Boolean(f.left_on) })))
    .filter((c) => !c.left)
    .sort((a, b) => a.name.localeCompare(b.name, 'cs'))

  const move = (from: number, by: number) => {
    const copy = [...items]
    const [item] = copy.splice(from, 1)
    copy.splice(from + by, 0, item!)
    setItems(copy)
  }

  return (
    <>
      <ol>
        {items.map((item, i) => {
          const child = children.find((c) => c.id === item.child_id)
          return (
            <li key={item.key}>
              {child?.name ?? concert.program.find((p) => p.child_id === item.child_id)?.child} – {item.piece} (
              {teachers.find((t) => t.id === item.teacher_id)?.name}){' '}
              <Badge kind={child?.photo_consent ? 'ok' : 'bad'}>{child?.photo_consent ? 'smí se fotit' : 'NEFOTIT'}</Badge>{' '}
              <button type="button" disabled={i === 0} aria-label="Posunout nahoru" onClick={() => move(i, -1)}>
                ↑
              </button>
              <button type="button" disabled={i === items.length - 1} aria-label="Posunout dolů" onClick={() => move(i, 1)}>
                ↓
              </button>
              <button type="button" className="danger" onClick={() => setItems(items.filter((x) => x.key !== item.key))}>
                Odebrat
              </button>
            </li>
          )
        })}
      </ol>
      <Form
        submit="Přidat do seznamu"
        reset
        onSubmit={async (v) => {
          setItems((old) => [
            ...old,
            { key: next, child_id: v.text('child_id'), teacher_id: v.text('teacher_id'), piece: v.text('piece') },
          ])
          setNext(next + 1)
        }}
      >
        <Field label="Žák">
          <select name="child_id" required defaultValue="">
            <option value="" disabled>
              Vyberte…
            </option>
            {children.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.parent}){c.photo_consent ? '' : ' – nefotit'}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Skladba">
          <input name="piece" required maxLength={300} />
        </Field>
        <TeacherSelect teachers={teachers} />
      </Form>
      <ActionButton
        kind="primary"
        confirm={
          concert.booked
            ? 'Koncert je rezervovaný: uložením programu se mohou zrušit další kolidující lekce. Uložit?'
            : undefined
        }
        action={async () => {
          const body: Item[] = items.map(({ child_id, teacher_id, piece }) => ({ child_id, teacher_id, piece }))
          const result = await api.put<{ cancelled: number }>(`school/office/concerts/${concert.id}/program`, body)
          onDone()
          return `Program uložen.${result.cancelled ? ` Zrušeno lekcí: ${result.cancelled}.` : ''}`
        }}
      >
        Uložit program
      </ActionButton>
    </>
  )
}

export function Concerts() {
  const concerts = useGet<Concert[]>('school/office/concerts')
  const families = useGet<FamilyRow[]>('school/office/families')
  const teachers = useGet<Teacher[]>('school/office/teachers')

  return (
    <Page title="Koncerty" intro="Koncert je v sále. Rezervací se obsadí sál a učitelé z programu a kolidující lekce zruší škola.">
      <Expand label="Nový koncert" kind="primary">
        {() => (
          <Form
            submit="Vytvořit koncert"
            reset
            onSubmit={async (v) => {
              await api.post('school/office/concerts', {
                title: v.text('title'),
                date: v.text('date'),
                start: v.text('start'),
                duration: v.number('duration'),
              })
              concerts.reload()
              return 'Vytvořeno. Teď doplňte program.'
            }}
          >
            <Field label="Název">
              <input name="title" required maxLength={200} />
            </Field>
            <DateField name="date" label="Datum" min={today()} />
            <TimeField defaultValue="17:00" />
            <Field label="Délka v minutách">
              <input name="duration" type="number" required min={15} max={360} defaultValue={120} />
            </Field>
          </Form>
        )}
      </Expand>
      <Load of={concerts}>
        {(list) => (
          <>
            {!list.length && <p className="muted">Zatím žádné koncerty.</p>}
            {list.map((c) => (
              <Card
                key={c.id}
                title={
                  <>
                    {c.title} {c.booked ? <Badge kind="ok">rezervováno</Badge> : <Badge kind="warn">nerezervováno</Badge>}
                  </>
                }
              >
                <p>
                  {fmtDate(c.date, 'cs', true)}, {c.start}–{endTime(c.start, c.duration)} · {c.building}, {c.room}
                </p>
                <ol>
                  {c.program.map((p, i) => (
                    <li key={i}>
                      {p.child}: {p.piece} ({p.teacher}){' '}
                      <Badge kind={p.photo_consent ? 'ok' : 'bad'}>{p.photo_consent ? 'smí se fotit' : 'NEFOTIT'}</Badge>
                    </li>
                  ))}
                </ol>
                {c.date >= today() && (
                  <Expand label="Upravit program">
                    {() => (
                      <Load of={families}>
                        {(f) => (
                          <Load of={teachers}>
                            {(t) => <Program concert={c} families={f} teachers={t} onDone={concerts.reload} />}
                          </Load>
                        )}
                      </Load>
                    )}
                  </Expand>
                )}
                {c.booked && c.date >= today() && (
                  <div className="buttons">
                    <ActionButton
                      kind="danger"
                      confirm="Zrušit rezervaci? Sál a učitelé se uvolní. Zrušené lekce zůstanou zrušené – ty, které se mají konat, obnovte v Lekcích."
                      action={async () => {
                        await api.post(`school/office/concerts/${c.id}/unbook`)
                        concerts.reload()
                      }}
                    >
                      Zrušit rezervaci
                    </ActionButton>
                  </div>
                )}
                {!c.booked && (
                  <>
                    {c.program.length > 0 && (
                      <>
                        <h3>Lekce, které rezervace zruší ({c.clashing.length})</h3>
                        <ul className="list">
                          {c.clashing.map((l) => (
                            <li key={l.id}>
                              <LessonSummary lesson={l} teacher />
                            </li>
                          ))}
                        </ul>
                      </>
                    )}
                    <div className="buttons">
                      <ActionButton
                        kind="primary"
                        disabled={!c.program.length}
                        confirm={`Rezervovat koncert? Zruší se lekcí: ${c.clashing.length}. Rodiče dostanou zprávy.`}
                        action={async () => {
                          await api.post(`school/office/concerts/${c.id}/book`)
                          concerts.reload()
                        }}
                      >
                        Rezervovat
                      </ActionButton>
                      <ActionButton
                        kind="danger"
                        confirm="Smazat koncert?"
                        action={async () => {
                          await api.delete(`school/office/concerts/${c.id}`)
                          concerts.reload()
                        }}
                      >
                        Smazat
                      </ActionButton>
                    </div>
                  </>
                )}
              </Card>
            ))}
          </>
        )}
      </Load>
    </Page>
  )
}
