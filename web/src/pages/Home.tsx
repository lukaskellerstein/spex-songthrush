import { Title } from '@mantine/core'
import type { Me } from '../api'
import { useT } from '../i18n'

export function Home({ me }: { me: Me }) {
  const t = useT()
  return (
    <Title order={2}>
      {t('home.welcome')}, {me.name}
    </Title>
  )
}
