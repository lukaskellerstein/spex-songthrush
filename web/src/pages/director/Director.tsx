import { useState } from 'react'
import { Field, Form, Load, Page, Table } from '../../components/ui'
import { api } from '../../lib/api'
import { PRICE_CODES } from '../../lib/format'
import { useGet } from '../../lib/hooks'

interface Prices {
  codes: string[]
  years: Record<string, Record<string, number>>
  school_years: string[]
}

export function PricesAdmin() {
  const prices = useGet<Prices>('billing/office/prices')
  const [chosen, setChosen] = useState('')
  return (
    <Page title="Ceny za pololetí">
      <Load of={prices}>
        {(d) => {
          // First the newest year that has no prices yet, else the newest one.
          const year = chosen || d.school_years.find((y) => !d.years[y]) || d.school_years.at(-1)
          if (!year) return <p>Nejprve musí být zadané pololetí (Školní rok).</p>
          const own = d.years[year]
          const previousYear = Object.keys(d.years)
            .filter((y) => y < year)
            .sort()
            .at(-1)
          const values = own ?? (previousYear ? d.years[previousYear] : undefined)
          return (
            <>
              <div className="toolbar">
                <Field label="Školní rok">
                  <select value={year} onChange={(e) => setChosen(e.target.value)}>
                    {d.school_years.map((y) => (
                      <option key={y} value={y}>
                        {y}
                        {d.years[y] ? '' : ' (bez cen)'}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>
              {!own && previousYear && <p role="status">Předvyplněno podle roku {previousYear}. Ceny platí až po uložení.</p>}
              <Form
                key={year}
                submit="Uložit ceny"
                confirm={`Uložit ceny pro školní rok ${year}?`}
                onSubmit={async (v) => {
                  const amounts = Object.fromEntries(d.codes.filter((c) => v.text(c) !== '').map((c) => [c, v.number(c)]))
                  await api.put('billing/director/prices', { school_year: year, amounts })
                  prices.reload()
                  return 'Ceny uloženy.'
                }}
              >
                {d.codes.map((code) => (
                  <Field key={code} label={`${PRICE_CODES[code]?.cs ?? code} (Kč)`}>
                    <input name={code} type="number" min={0} max={1000000} step={1} required defaultValue={values?.[code]} />
                  </Field>
                ))}
              </Form>
            </>
          )
        }}
      </Load>
    </Page>
  )
}

interface Rate {
  teacher_id: string
  teacher: string
  active: boolean
  individual: number | null
  group: number | null
}

export function Rates() {
  const rates = useGet<Rate[]>('billing/director/rates')
  return (
    <Page title="Hodinové sazby učitelů" intro="Částky v Kč za hodinu výuky.">
      <Load of={rates}>
        {(list) => (
          <Table head={['Učitel', 'Sazby']} empty="Zatím žádní učitelé.">
            {list.map((r) => (
              <tr key={r.teacher_id}>
                <td>
                  {r.teacher}
                  {!r.active && ' (neaktivní)'}
                </td>
                <td>
                  <Form
                    className="row"
                    submit="Uložit"
                    onSubmit={async (v) => {
                      await api.put(`billing/director/rates/${r.teacher_id}`, {
                        individual: v.number('individual'),
                        group: v.number('group'),
                      })
                      rates.reload()
                      return 'Uloženo.'
                    }}
                  >
                    <Field label="Individuální">
                      <input name="individual" type="number" min={0} max={100000} required defaultValue={r.individual ?? ''} />
                    </Field>
                    <Field label="Skupinové">
                      <input name="group" type="number" min={0} max={100000} required defaultValue={r.group ?? ''} />
                    </Field>
                  </Form>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Load>
    </Page>
  )
}
