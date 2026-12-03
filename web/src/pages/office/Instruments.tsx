import { useState } from 'react'
import { ActionButton, Badge, Card, Check, Expand, Field, Form, Load, Page, Table } from '../../components/ui'
import { api } from '../../lib/api'
import { INSTRUMENTS, INSTRUMENT_STATUS, fmtDate, termLabel, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { FamilyRow, Rental } from '../../lib/types'

interface Instrument {
  id: string
  number: string
  kind: string
  size: string
  status: string
  condition: string
}

interface Data {
  instruments: Instrument[]
  rentals: Rental[]
  children: { id: string; name: string }[]
}

function InstrumentForm({ item, onDone }: { item?: Instrument; onDone: () => void }) {
  return (
    <Form
      submit="Uložit nástroj"
      reset={!item}
      onSubmit={async (v) => {
        const body = {
          number: v.text('number'),
          kind: v.text('kind'),
          size: v.text('size'),
          // A rented instrument stays rented whatever is sent; only a return ends a rental.
          status: v.text('status') || 'available',
          condition: v.text('condition'),
        }
        if (item) await api.patch(`billing/office/instruments/${item.id}`, body)
        else await api.post('billing/office/instruments', body)
        onDone()
        return 'Uloženo.'
      }}
    >
      <Field label="Číslo nástroje">
        <input name="number" required maxLength={20} defaultValue={item?.number} />
      </Field>
      <Field label="Druh">
        <select name="kind" defaultValue={item?.kind ?? 'violin'}>
          {['violin', 'cello', 'flute', 'guitar'].map((k) => (
            <option key={k} value={k}>
              {INSTRUMENTS[k]!.cs}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Velikost" hint="U houslí např. 1/2, 3/4">
        <input name="size" maxLength={10} defaultValue={item?.size} />
      </Field>
      {item?.status !== 'rented' && (
        <Field label="Stav">
          <select name="status" defaultValue={item?.status ?? 'available'}>
            <option value="available">volný</option>
            <option value="repair">v opravě</option>
            <option value="retired">vyřazený</option>
          </select>
        </Field>
      )}
      <Field label="Kondice / poznámka">
        <input name="condition" maxLength={300} defaultValue={item?.condition} />
      </Field>
    </Form>
  )
}

function RentForm({ item, children, onDone }: { item: Instrument; children: { id: string; label: string }[]; onDone: () => void }) {
  const terms = useGet<{ id: string; label: string; start: string }[]>('billing/office/terms')
  return (
    <Load of={terms}>
      {(list) => {
        const running = [...list].reverse().find((t) => t.start <= today()) ?? list[0]
        return (
          <Form
            submit="Půjčit"
            onSubmit={async (v) => {
              await api.post('billing/office/rentals', {
                instrument_id: item.id,
                child_id: v.text('child_id'),
                term_id: v.text('term_id'),
              })
              onDone()
            }}
          >
            <Field label="Žák (rodič)">
              <select name="child_id" required defaultValue="">
                <option value="" disabled>
                  Vyberte…
                </option>
                {children.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Pololetí">
              <select name="term_id" required defaultValue={running?.id}>
                {list.map((t) => (
                  <option key={t.id} value={t.id}>
                    {termLabel(t.label, 'cs')}
                  </option>
                ))}
              </select>
            </Field>
          </Form>
        )
      }}
    </Load>
  )
}

export function Instruments() {
  const data = useGet<Data>('billing/office/instruments')
  const families = useGet<FamilyRow[]>('school/office/families')
  const [filter, setFilter] = useState('')

  const parents = new Map(families.data?.flatMap((f) => f.children.map((c) => [c.id, f.name] as const)))

  return (
    <Page title="Nástroje k půjčení">
      <Load of={data}>
        {(d) => {
          const children = d.children.map((c) => ({
            id: c.id,
            label: parents.has(c.id) ? `${c.name} (${parents.get(c.id)})` : c.name,
          }))
          return (
            <>
              <Expand label="Přidat nástroj" kind="primary">
                {() => <InstrumentForm onDone={data.reload} />}
              </Expand>
              <div className="toolbar">
                <Field label="Stav">
                  <select value={filter} onChange={(e) => setFilter(e.target.value)}>
                    <option value="">všechny</option>
                    {Object.entries(INSTRUMENT_STATUS).map(([k, n]) => (
                      <option key={k} value={k}>
                        {n}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>
              <Card title="Nástroje">
                <ul className="list">
                  {d.instruments
                    .filter((i) => !filter || i.status === filter)
                    .map((i) => {
                      const open = d.rentals.find((r) => r.instrument_id === i.id && !r.returned_on)
                      return (
                        <li key={i.id}>
                          <p>
                            <strong>{i.number}</strong> {INSTRUMENTS[i.kind]?.cs} {i.size}{' '}
                            <Badge kind={i.status === 'available' ? 'ok' : i.status === 'repair' ? 'warn' : 'plain'}>
                              {INSTRUMENT_STATUS[i.status]}
                            </Badge>
                            {open && ` · ${open.child} od ${fmtDate(open.rented_on, 'cs')}`}
                            {i.condition && <span className="muted"> · {i.condition}</span>}
                          </p>
                          <div className="buttons">
                            <Expand label={i.status === 'repair' ? 'Upravit / oprava hotova' : 'Upravit / do opravy'}>
                              {() => <InstrumentForm item={i} onDone={data.reload} />}
                            </Expand>
                            {i.status === 'available' && (
                              <Expand label="Půjčit">{() => <RentForm item={i} children={children} onDone={data.reload} />}</Expand>
                            )}
                            {open && (
                              <Expand label="Zapsat vrácení">
                                {() => (
                                  <Form
                                    submit="Zapsat vrácení"
                                    onSubmit={async (v) => {
                                      await api.post(`billing/office/rentals/${open.id}/return`, {
                                        condition: v.text('condition'),
                                        note: v.text('note'),
                                        needs_repair: v.checked('needs_repair'),
                                      })
                                      data.reload()
                                    }}
                                  >
                                    <Field label="V jakém stavu se vrátil">
                                      <select name="condition">
                                        <option value="good">v dobrém stavu (kauce se vrací)</option>
                                        <option value="damaged">poškozený</option>
                                      </select>
                                    </Field>
                                    <Field label="Popis stavu">
                                      <input name="note" required maxLength={300} defaultValue={i.condition} />
                                    </Field>
                                    <Check name="needs_repair" label="musí do opravy" />
                                  </Form>
                                )}
                              </Expand>
                            )}
                          </div>
                        </li>
                      )
                    })}
                </ul>
              </Card>
              <Card title="Půjčky a kauce">
                <Table head={['Nástroj', 'Žák', 'Půjčeno', 'Vráceno', 'Kauce']} empty="Žádné půjčky.">
                  {d.rentals.map((r) => (
                    <tr key={r.id}>
                      <td>
                        {r.number} {INSTRUMENTS[r.kind]?.cs}
                      </td>
                      <td>{r.child}</td>
                      <td>{fmtDate(r.rented_on, 'cs')}</td>
                      <td>
                        {r.returned_on
                          ? `${fmtDate(r.returned_on, 'cs')}, ${r.return_condition === 'good' ? 'v pořádku' : 'poškozený'}: ${r.return_note}`
                          : '—'}
                      </td>
                      <td>
                        {r.deposit_returned_on ? (
                          `vrácena ${fmtDate(r.deposit_returned_on, 'cs')}`
                        ) : r.return_condition === 'good' && r.deposit_paid ? (
                          <ActionButton
                            confirm={`Potvrdit, že jste kauci za ${r.number} (${r.child}) vyplatili?`}
                            action={async () => {
                              await api.post(`billing/office/rentals/${r.id}/deposit-returned`)
                              data.reload()
                            }}
                          >
                            Kauce vyplacena
                          </ActionButton>
                        ) : r.return_condition === 'damaged' ? (
                          'nevrací se (poškození)'
                        ) : !r.deposit_paid ? (
                          'zatím nezaplacena'
                        ) : (
                          'drží škola'
                        )}
                      </td>
                    </tr>
                  ))}
                </Table>
              </Card>
            </>
          )
        }}
      </Load>
    </Page>
  )
}
