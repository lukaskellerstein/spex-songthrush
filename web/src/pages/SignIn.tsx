import { Alert, Anchor, Button, PasswordInput, Stack, Text, TextInput, Title } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, type Me } from '../api'
import { errorKey, useLanguage, useT, type Key } from '../i18n'

export function ParentSignIn() {
  const t = useT()
  const language = useLanguage()
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const [error, setError] = useState<Key>()

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError(undefined)
    try {
      await api('/api/identity/parent-link', { email, language })
      setSent(true)
    } catch (failure) {
      setError(errorKey(failure))
    }
  }

  return (
    <Stack>
      <Title order={2}>{t('signin.parentTitle')}</Title>
      {sent ? (
        <Alert color="green">{t('signin.linkSent')}</Alert>
      ) : (
        <form onSubmit={submit}>
          <Stack>
            <Text>{t('signin.parentHelp')}</Text>
            <TextInput
              type="email"
              required
              label={t('field.email')}
              value={email}
              onChange={(event) => setEmail(event.currentTarget.value)}
            />
            {error && <Alert color="red">{t(error)}</Alert>}
            <Button type="submit">{t('signin.sendLink')}</Button>
          </Stack>
        </form>
      )}
      <Anchor component={Link} to="/apply">
        {t('signin.toApply')}
      </Anchor>
      <Anchor component={Link} to="/staff">
        {t('signin.toStaff')}
      </Anchor>
    </Stack>
  )
}

export function StaffSignIn({ onSignedIn }: { onSignedIn: (me: Me) => void }) {
  const t = useT()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<Key>()

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError(undefined)
    try {
      onSignedIn(await api<Me>('/api/identity/login', { email, password }))
    } catch (failure) {
      setError(errorKey(failure))
    }
  }

  return (
    <Stack>
      <Title order={2}>{t('signin.staffTitle')}</Title>
      <form onSubmit={submit}>
        <Stack>
          <TextInput
            type="email"
            required
            label={t('field.email')}
            value={email}
            onChange={(event) => setEmail(event.currentTarget.value)}
          />
          <PasswordInput
            required
            label={t('field.password')}
            value={password}
            onChange={(event) => setPassword(event.currentTarget.value)}
          />
          {error && <Alert color="red">{t(error)}</Alert>}
          <Button type="submit">{t('signin.submit')}</Button>
        </Stack>
      </form>
      <Anchor component={Link} to="/">
        {t('signin.toParent')}
      </Anchor>
    </Stack>
  )
}

// A button, not an automatic sign-in: mail scanners open links and would use them up.
export function SignInLink({ onSignedIn }: { onSignedIn: (me: Me) => void }) {
  const t = useT()
  const [token] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('token'))
  const [failed, setFailed] = useState(!token)

  async function signIn() {
    try {
      onSignedIn(await api<Me>('/api/identity/parent-link/redeem', { token }))
    } catch {
      setFailed(true)
    }
  }

  return (
    <Stack>
      <Title order={2}>{t('signin.linkTitle')}</Title>
      {failed ? (
        <>
          <Alert color="red">{t('signin.linkInvalid')}</Alert>
          <Anchor href="/">{t('signin.newLink')}</Anchor>
        </>
      ) : (
        <Button onClick={signIn}>{t('signin.submit')}</Button>
      )}
    </Stack>
  )
}
