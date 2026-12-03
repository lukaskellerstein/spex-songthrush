import { Badge, Card, Expand, Field, Form, Load, Page, ActionButton } from '../../components/ui'
import { api } from '../../lib/api'
import { useGet } from '../../lib/hooks'
import type { Account } from '../../lib/types'

/** The office makes teacher accounts, the director office accounts. */
export function Accounts({ role }: { role: 'teacher' | 'office' }) {
  const accounts = useGet<Account[]>('identity/accounts')
  const title = role === 'teacher' ? 'Účty učitelů' : 'Účty kanceláře'
  return (
    <Page title={title}>
      <Card title="Nový účet">
        <Form
          submit="Vytvořit účet"
          reset
          onSubmit={async (v) => {
            await api.post('identity/accounts', {
              email: v.text('email'),
              name: v.text('name'),
              role,
              password: v.data.get('password'),
            })
            accounts.reload()
            return 'Účet vytvořen. Heslo předejte osobně.'
          }}
        >
          <Field label="Jméno a příjmení">
            <input name="name" required maxLength={200} autoComplete="off" />
          </Field>
          <Field label="E-mail">
            <input name="email" type="email" required maxLength={200} autoComplete="off" />
          </Field>
          <Field label="První heslo" hint="Alespoň 10 znaků.">
            <input name="password" type="text" required minLength={10} maxLength={200} autoComplete="off" />
          </Field>
        </Form>
      </Card>
      <Load of={accounts}>
        {(list) => (
          <div className="card">
            <ul className="list">
              {list
                .filter((a) => a.role === role)
                .map((a) => (
                  <li key={a.id}>
                    <p>
                      <strong>{a.name}</strong> · {a.email} {a.active ? <Badge kind="ok">aktivní</Badge> : <Badge>vypnutý</Badge>}
                    </p>
                    <div className="buttons">
                      <Expand label="Jméno / nové heslo">
                        {() => (
                          <Form
                            submit="Uložit"
                            onSubmit={async (v) => {
                              const password = String(v.data.get('password') ?? '')
                              await api.patch(`identity/accounts/${a.id}`, { name: v.text('name'), password: password || null })
                              accounts.reload()
                              return password ? 'Uloženo, nové heslo platí.' : 'Uloženo.'
                            }}
                          >
                            <Field label="Jméno">
                              <input name="name" required maxLength={200} defaultValue={a.name} />
                            </Field>
                            <Field label="Nové heslo" hint="Nechte prázdné, pokud se nemění. Alespoň 10 znaků.">
                              <input name="password" type="text" minLength={10} maxLength={200} autoComplete="off" />
                            </Field>
                          </Form>
                        )}
                      </Expand>
                      <ActionButton
                        kind={a.active ? 'danger' : undefined}
                        confirm={a.active ? `Vypnout účet ${a.name}? Nebude se moci přihlásit.` : `Znovu zapnout účet ${a.name}?`}
                        action={async () => {
                          await api.patch(`identity/accounts/${a.id}`, { active: !a.active })
                          accounts.reload()
                        }}
                      >
                        {a.active ? 'Vypnout účet' : 'Zapnout účet'}
                      </ActionButton>
                    </div>
                  </li>
                ))}
            </ul>
          </div>
        )}
      </Load>
    </Page>
  )
}
