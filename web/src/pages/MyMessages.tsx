import { Checkbox, Text } from '@mantine/core'
import { api } from '../api'
import { useT, type Key } from '../i18n'
import { useData } from '../useData'
import { Page } from './Page'

interface Choice {
  kind: string
  on: boolean
  always: boolean
}

export function MyMessages() {
  const t = useT()
  const { data, error, notice, run } = useData<Choice[]>('/api/messages/my/choices')

  return (
    <Page title="nav.messages" error={error} notice={notice}>
      <Text size="sm">{t('messages.help')}</Text>
      {data?.map((choice) => (
        <Checkbox
          key={choice.kind}
          label={t(`message.${choice.kind}` as Key)}
          description={choice.always ? t('messages.always') : undefined}
          checked={choice.on}
          disabled={choice.always}
          onChange={(event) => {
            const on = event.currentTarget.checked
            void run(() => api(`/api/messages/my/choices/${choice.kind}`, { on }, 'PUT'))
          }}
        />
      ))}
    </Page>
  )
}
