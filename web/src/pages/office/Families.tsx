import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { DateField } from '../../components/fields'
import { ActionButton, Badge, Card, Expand, Field, Form, Load, Note, Page, Table } from '../../components/ui'
import { api, query } from '../../lib/api'
import { WEEKDAYS, courseName, fmtDate, fmtMoment, money, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { FamilyRow, Invoice, Message, Slot, Term } from '../../lib/types'
import { termTitle } from './common'
import { MessageLog } from './Messages'

const fold = (text: string) => text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase()

export function Families() {
  const families = useGet<FamilyRow[]>('school/office/families')
  const [search, setSearch] = useState('')
  return (
    <Page title="Rodiny">
      <div className="toolbar">
        <Field label="Hledat (jméno rodiče, dítě, e-mail, telefon)">
          <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
        </Field>
      </div>
      <Load of={families}>
        {(list) => (
          <Table head={['Rodič', 'Děti', 'Kontakt', '']}>
            {list
              .filter((f) =>
                fold([f.name, f.email, f.phone, ...f.children.map((c) => c.name)].join(' ')).includes(fold(search)),
              )
              .map((f) => (
                <tr key={f.id}>
                  <td>
                    <Link to={`/office/families/${f.id}`}>{f.name}</Link>
                  </td>
                  <td>{f.children.map((c) => c.name).join(', ')}</td>
                  <td>
                    {f.email}
                    <br />
                    {f.phone}
                  </td>
                  <td>
                    {f.left_on && <Badge>odešli {fmtDate(f.left_on, 'cs')}</Badge>}{' '}
                    {f.makeup_blocked && <Badge kind="bad">dluh po splatnosti</Badge>}
                  </td>
                </tr>
              ))}
          </Table>
        )}
      </Load>
    </Page>
  )
}

type FamilyDetailData = FamilyRow & {
  /* `id` is the enrolment's id. */
  enrolments: (Slot & { child: string; term: Term; from: string; to: string | null })[]
}

function EndEnrolment({ row, onDone }: { row: FamilyDetailData['enrolments'][number]; onDone: () => void }) {
  return (
    <Form
      submit="Ukončit zápis"
      confirm={`Ukončit zápis: ${row.child}, ${courseName(row.course, 'cs')}? Pozdější lekce se z rozvrhu odstraní.`}
      onSubmit={async (v) => {
        await api.post(`school/office/enrolments/${row.id}/end`, { end_date: v.text('end_date') })
        onDone()
        return 'Zápis ukončen.'
      }}
    >
      <DateField name="end_date" label="Poslední den" defaultValue={today()} />
    </Form>
  )
}

export function FamilyDetail() {
  const { id = '' } = useParams()
  const family = useGet<FamilyDetailData>(`school/office/families/${id}`)
  const invoices = useGet<Invoice[]>(`billing/office/invoices${query({ family_id: id })}`)
  const messages = useGet<Message[]>(`messages/office/messages${query({ family_id: id })}`)

  return (
    <Load of={family}>
      {(f) => (
        <Page title={f.name}>
          {f.left_on && (
            <Note kind="warn">
              Rodina odešla {fmtDate(f.left_on, 'cs')}. Údaje se rok po odchodu smažou, faktury se uchovávají deset let.
            </Note>
          )}
          {f.makeup_blocked && <Note kind="error">Faktura je přes 30 dní po splatnosti: rodina nemůže objednávat náhrady ani dostat místo v dalším pololetí.</Note>}
          <Card title="Údaje">
            <Form
              key={f.id}
              submit="Uložit"
              onSubmit={async (v) => {
                await api.patch(`school/office/families/${f.id}`, {
                  name: v.text('name'),
                  email: v.text('email'),
                  phone: v.text('phone'),
                  language: v.text('language'),
                  address: v.text('address'),
                })
                family.reload()
                return 'Uloženo.'
              }}
            >
              <Field label="Jméno rodiče">
                <input name="name" required defaultValue={f.name} maxLength={200} />
              </Field>
              <Field label="E-mail (slouží k přihlášení)">
                <input name="email" type="email" required defaultValue={f.email} maxLength={200} />
              </Field>
              <Field label="Telefon">
                <input name="phone" type="tel" defaultValue={f.phone} maxLength={50} />
              </Field>
              <Field label="Adresa">
                <input name="address" defaultValue={f.address} maxLength={300} />
              </Field>
              <Field label="Jazyk zpráv">
                <select name="language" defaultValue={f.language}>
                  <option value="cs">čeština</option>
                  <option value="en">angličtina</option>
                </select>
              </Field>
            </Form>
          </Card>

          <Card title="Děti">
            <ul className="list">
              {f.children.map((c) => (
                <li key={c.id}>
                  {c.name}, nar. {fmtDate(c.birth_date, 'cs')} · fotografování:{' '}
                  {c.photo_consent === null ? 'neodpovězeno (= ne)' : c.photo_consent ? 'ano' : 'ne'}
                </li>
              ))}
            </ul>
          </Card>

          <Card title="Zápisy">
            <ul className="list">
              {f.enrolments.length === 0 && <li className="muted">Žádné.</li>}
              {f.enrolments.map((e) => (
                <li key={e.id}>
                  <p>
                    <strong>{e.child}</strong>: {courseName(e.course, 'cs', true)} · {termTitle(e.term)}
                    <br />
                    {WEEKDAYS.cs[e.weekday]} {e.start}, {e.teacher_name}, {e.building}, {e.room}
                    <br />
                    od {fmtDate(e.from, 'cs')}
                    {e.to && ` do ${fmtDate(e.to, 'cs')}`}
                  </p>
                  {!e.to && e.term.end >= today() && (
                    <Expand label="Ukončit zápis" kind="danger">
                      {() => <EndEnrolment row={e} onDone={family.reload} />}
                    </Expand>
                  )}
                </li>
              ))}
            </ul>
          </Card>

          <Card title="Faktury">
            <Load of={invoices}>
              {(list) => (
                <Table head={['Číslo', 'Pololetí', 'Částka', 'Stav']}>
                  {list.map((x) => (
                    <tr key={x.id}>
                      <td>
                        <Link to={`/office/invoices/${x.id}`}>{x.number}</Link>
                      </td>
                      <td>{x.term}</td>
                      <td className="num">{money(x.total, 'cs')}</td>
                      <td>{x.status === 'paid' ? 'zaplaceno' : x.status === 'cancelled' ? 'stornováno' : x.overdue ? 'po splatnosti 30+ dní' : 'nezaplaceno'}</td>
                    </tr>
                  ))}
                </Table>
              )}
            </Load>
          </Card>

          <Card title="Odeslané zprávy">
            <Expand label="Zobrazit">
              {() => <Load of={messages}>{(list) => <MessageLog messages={list} at={(m) => fmtMoment(m.at, 'cs')} />}</Load>}
            </Expand>
          </Card>

          {!f.left_on && (
            <Card title="Rodina odchází">
              <p>
                Ukončí se všechny zápisy a otevřené přihlášky. Údaje rodiny se <strong>za jeden rok smažou</strong>; faktury se
                podle zákona uchovávají <strong>deset let</strong>.
              </p>
              <ActionButton
                kind="danger"
                confirm={`Opravdu rodina ${f.name} odchází ze školy? Zápisy se ukončí dnešním dnem.`}
                action={async () => {
                  await api.post(`school/office/families/${f.id}/leave`)
                  family.reload()
                }}
              >
                Rodina odchází
              </ActionButton>
            </Card>
          )}
        </Page>
      )}
    </Load>
  )
}
