import { useEffect, useState } from 'react'
import { Card, ErrorNote, Expand, Field, Form, Load, Page, Table } from '../../components/ui'
import { api } from '../../lib/api'
import { INSTRUMENTS, fmtMoment } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import type { GroupCourse, Message, Teacher } from '../../lib/types'

const CATEGORY: Record<string, string> = {
  offer: 'nabídka',
  trial: 'zkušební hodina',
  continuation: 'pokračování',
  cancelled: 'zrušená lekce',
  moved: 'přesunutá lekce',
  makeup: 'náhradní hodina',
  invoice: 'faktura',
  reminder: 'připomínka platby',
  summer_booked: 'letní kurz: přihlášení',
  summer_cancelled: 'letní kurz: vrácení peněz',
  announcement: 'oznámení',
}

export function MessageLog({ messages, at }: { messages: Message[]; at: (m: Message) => string }) {
  return (
    <Table head={['Kdy', 'Komu', 'Zpráva']} empty="Žádné zprávy.">
      {messages.map((m) => (
        <tr key={m.id}>
          <td>{at(m)}</td>
          <td>
            {m.to}
            <br />
            <span className="muted">
              {m.channel === 'sms' ? 'SMS' : 'e-mail'} · {CATEGORY[m.category] ?? m.category}
            </span>
          </td>
          <td>
            <strong>{m.subject}</strong>
            <Expand label="Text">{() => <p className="pre">{m.body}</p>}</Expand>
          </td>
        </tr>
      ))}
    </Table>
  )
}

interface Announcement {
  id: string
  audience: { type: string; id: string | null }
  subject: string
  body: string
  sent_by: string
  sent_to: number
  at: string
}

function Compose({ teachers, groups, onSent }: { teachers: Teacher[]; groups: GroupCourse[]; onSent: () => void }) {
  const [type, setType] = useState('school')
  const [id, setId] = useState('')
  const [count, setCount] = useState<{ key: string; families?: number; error?: unknown }>({ key: '' })

  const audience = { type, id: type === 'school' ? null : id || null }
  const key = type === 'school' ? 'school' : id ? `${type}:${id}` : ''

  useEffect(() => {
    if (!key) return
    let current = true
    const [kind, value] = key.split(':')
    api.post<{ families: number }>('messages/office/announcements/count', { type: kind, id: value ?? null }).then(
      (r) => current && setCount({ key, families: r.families }),
      (error) => current && setCount({ key, error }),
    )
    return () => {
      current = false
    }
  }, [key])

  const families = count.key === key ? count.families : undefined
  const options: [string, string][] =
    type === 'teacher'
      ? teachers.map((t) => [t.id, t.name])
      : type === 'instrument'
        ? Object.entries(INSTRUMENTS).map(([code, n]) => [code, n.cs])
        : groups.map((g) => [g.id, g.name_cs])

  return (
    <Form
      submit={families === undefined ? 'Odeslat' : `Odeslat (${families} rodin)`}
      onSubmit={async (v) => {
        const recipients = await api.post<{ families: number }>('messages/office/announcements/count', audience)
        if (!window.confirm(`Odeslat e-mail ${recipients.families} rodinám?`)) return 'Neodesláno.'
        const result = await api.post<{ sent: number }>('messages/office/announcements', {
          audience,
          subject_cs: v.text('subject_cs'),
          body_cs: v.text('body_cs'),
          subject_en: v.text('subject_en'),
          body_en: v.text('body_en'),
        })
        onSent()
        return `Odesláno ${result.sent} rodinám.`
      }}
    >
      <Field label="Komu">
        <select
          value={type}
          onChange={(e) => {
            setType(e.target.value)
            setId('')
          }}
        >
          <option value="school">rodičům celé školy</option>
          <option value="teacher">rodičům žáků jednoho učitele</option>
          <option value="instrument">rodičům žáků jednoho nástroje</option>
          <option value="group">rodičům žáků skupinového kurzu</option>
        </select>
      </Field>
      {type !== 'school' && (
        <Field label="Vyberte">
          <select required value={id} onChange={(e) => setId(e.target.value)}>
            <option value="" disabled>
              Vyberte…
            </option>
            {options.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>
      )}
      {count.key === key && <ErrorNote error={count.error} />}
      <p role="status">
        Počet příjemců: <strong>{families ?? '—'}</strong>{' '}
        <span className="muted">(bez rodičů, kteří si oznámení vypnuli)</span>
      </p>
      <Field label="Předmět (česky)">
        <input name="subject_cs" required maxLength={200} />
      </Field>
      <Field label="Text (česky)">
        <textarea name="body_cs" required maxLength={5000} rows={6} />
      </Field>
      <Field label="Předmět (anglicky, nepovinné)">
        <input name="subject_en" maxLength={200} lang="en" />
      </Field>
      <Field
        label="Text (anglicky, nepovinné)"
        hint="Anglicky mluvící rodiny dostanou angličtinu jen když vyplníte předmět i text; jinak češtinu."
      >
        <textarea name="body_en" maxLength={5000} rows={6} lang="en" />
      </Field>
    </Form>
  )
}

export function Messages() {
  const teachers = useGet<Teacher[]>('school/office/teachers')
  const groups = useGet<GroupCourse[]>('school/office/group-courses')
  const history = useGet<Announcement[]>('messages/office/announcements')
  const log = useGet<Message[]>('messages/office/messages')

  const audienceName = (a: Announcement['audience']) =>
    a.type === 'school'
      ? 'celá škola'
      : a.type === 'teacher'
        ? `žáci učitele ${teachers.data?.find((t) => t.id === a.id)?.name ?? ''}`
        : a.type === 'instrument'
          ? `nástroj ${INSTRUMENTS[a.id ?? '']?.cs ?? ''}`
          : `kurz ${groups.data?.find((g) => g.id === a.id)?.name_cs ?? ''}`

  return (
    <Page title="Zprávy">
      <Card title="Napsat rodičům">
        <Load of={teachers}>
          {(t) => (
            <Load of={groups}>
              {(g) => (
                <Compose
                  teachers={t}
                  groups={g}
                  onSent={() => {
                    history.reload()
                    log.reload()
                  }}
                />
              )}
            </Load>
          )}
        </Load>
      </Card>
      <Card title="Historie hromadných e-mailů">
        <Load of={history}>
          {(list) => (
            <Table head={['Kdy a kdo', 'Komu', 'Zpráva']} empty="Zatím nic.">
              {list.map((a) => (
                <tr key={a.id}>
                  <td>
                    {fmtMoment(a.at, 'cs')}
                    <br />
                    {a.sent_by}
                  </td>
                  <td>
                    {audienceName(a.audience)} ({a.sent_to} rodin)
                  </td>
                  <td>
                    <strong>{a.subject}</strong>
                    <Expand label="Text">{() => <p className="pre">{a.body}</p>}</Expand>
                  </td>
                </tr>
              ))}
            </Table>
          )}
        </Load>
      </Card>
      <Card title="Všechny odeslané zprávy (posledních 200)">
        <Expand label="Zobrazit">
          {() => <Load of={log}>{(list) => <MessageLog messages={list} at={(m) => fmtMoment(m.at, 'cs')} />}</Load>}
        </Expand>
      </Card>
    </Page>
  )
}
