import { Field, Form, Page } from '../components/ui'
import { api } from '../lib/api'
import { UserError } from '../lib/errors'

export function PasswordPage() {
  return (
    <Page title="Změna hesla">
      <Form
        submit="Změnit heslo"
        onSubmit={async (v) => {
          if (v.data.get('new') !== v.data.get('again')) throw new UserError('Hesla se neshodují, heslo se nezměnilo.')
          await api.post('identity/me/password', { old: v.data.get('old'), new: v.data.get('new') })
          return 'Heslo je změněné.'
        }}
      >
        <Field label="Současné heslo">
          <input name="old" type="password" required autoComplete="current-password" />
        </Field>
        <Field label="Nové heslo" hint="Alespoň 10 znaků.">
          <input name="new" type="password" required minLength={10} autoComplete="new-password" />
        </Field>
        <Field label="Nové heslo ještě jednou">
          <input
            name="again"
            type="password"
            required
            minLength={10}
            autoComplete="new-password"
            onChange={(e) => {
              const first = e.currentTarget.form?.elements.namedItem('new') as HTMLInputElement
              e.currentTarget.setCustomValidity(e.currentTarget.value === first.value ? '' : 'Hesla se neshodují.')
            }}
          />
        </Field>
      </Form>
    </Page>
  )
}
