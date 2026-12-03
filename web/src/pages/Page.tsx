import { Alert, Stack, Title } from '@mantine/core'
import type { ReactNode } from 'react'
import { useT, type Key } from '../i18n'

export function Page(props: { title: Key; error?: Key; notice?: Key; children: ReactNode }) {
  const t = useT()
  return (
    <Stack>
      <Title order={2}>{t(props.title)}</Title>
      {props.error && <Alert color="red">{t(props.error)}</Alert>}
      {props.notice && <Alert color="green">{t(props.notice)}</Alert>}
      {props.children}
    </Stack>
  )
}
