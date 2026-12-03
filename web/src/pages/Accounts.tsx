import { Alert, Button, Group, PasswordInput, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api } from '../api'
import { errorKey, useT, type Key } from '../i18n'

interface Account {
  id: string
  email: string
  name: string
  role: string
  active: boolean
}

const EMPTY = { name: '', email: '', password: '' }

export function Accounts({ role, title }: { role: 'office' | 'teacher'; title: Key }) {
  const t = useT()
  const [accounts, setAccounts] = useState<Account[]>([])
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState<Key>()
  const [notice, setNotice] = useState<Key>()

  const fetchAccounts = useCallback(
    () =>
      api<Account[]>('/api/identity/staff').then((all) =>
        all.filter((account) => account.role === role),
      ),
    [role],
  )

  useEffect(() => {
    fetchAccounts().then(setAccounts, (failure) => setError(errorKey(failure)))
  }, [fetchAccounts])

  async function run(action: () => Promise<unknown>, done?: Key) {
    setError(undefined)
    setNotice(undefined)
    try {
      await action()
      setNotice(done)
      setAccounts(await fetchAccounts())
      return true
    } catch (failure) {
      setError(errorKey(failure))
      return false
    }
  }

  async function create(event: FormEvent) {
    event.preventDefault()
    if (await run(() => api('/api/identity/staff', { ...form, role }))) setForm(EMPTY)
  }

  const field = (name: keyof typeof EMPTY) => ({
    required: true,
    value: form[name],
    onChange: (event: { currentTarget: { value: string } }) => {
      const value = event.currentTarget.value
      setForm((current) => ({ ...current, [name]: value }))
    },
  })

  return (
    <Stack>
      <Title order={2}>{t(title)}</Title>
      {error && <Alert color="red">{t(error)}</Alert>}
      {notice && <Alert color="green">{t(notice)}</Alert>}
      <form onSubmit={create}>
        <Group align="flex-end">
          <TextInput label={t('field.name')} {...field('name')} />
          <TextInput type="email" label={t('field.email')} {...field('email')} />
          <PasswordInput
            label={t('field.password')}
            description={t('accounts.passwordHelp')}
            autoComplete="new-password"
            {...field('password')}
          />
          <Button type="submit">{t('accounts.create')}</Button>
        </Group>
      </form>
      <Table>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('field.name')}</Table.Th>
            <Table.Th>{t('field.email')}</Table.Th>
            <Table.Th />
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {accounts.map((account) => (
            <Row key={account.id} account={account} run={run} />
          ))}
        </Table.Tbody>
      </Table>
    </Stack>
  )
}

function Row(props: {
  account: Account
  run: (action: () => Promise<unknown>, done?: Key) => Promise<boolean>
}) {
  const { account, run } = props
  const t = useT()
  const [password, setPassword] = useState('')
  const url = `/api/identity/staff/${account.id}`

  async function reset(event: FormEvent) {
    event.preventDefault()
    const saved = await run(() => api(`${url}/password`, { password }), 'accounts.passwordSaved')
    if (saved) setPassword('')
  }

  function close() {
    if (window.confirm(t('accounts.confirmClose'))) {
      void run(() => api(`${url}/close`, undefined, 'POST'))
    }
  }

  return (
    <Table.Tr>
      <Table.Td>{account.name}</Table.Td>
      <Table.Td>{account.email}</Table.Td>
      <Table.Td>
        {account.active ? (
          <Group justify="flex-end">
            <form onSubmit={reset}>
              <Group>
                <PasswordInput
                  required
                  w={200}
                  aria-label={`${t('field.newPassword')}: ${account.name}`}
                  placeholder={t('field.newPassword')}
                  autoComplete="new-password"
                  value={password}
                  onChange={(event) => setPassword(event.currentTarget.value)}
                />
                <Button type="submit" variant="light">
                  {t('accounts.reset')}
                </Button>
              </Group>
            </form>
            <Button color="red" variant="subtle" onClick={close}>
              {t('accounts.close')}
            </Button>
          </Group>
        ) : (
          <Text c="dimmed">{t('accounts.closed')}</Text>
        )}
      </Table.Td>
    </Table.Tr>
  )
}
