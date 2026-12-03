import { Anchor, Checkbox, Stack, Text } from '@mantine/core'
import { api } from '../api'
import { useLanguage, useT } from '../i18n'
import { useData } from '../useData'
import type { Family } from './Families'
import { Page } from './Page'

export function MyFamily() {
  const t = useT()
  const locale = useLanguage() === 'cs' ? 'cs-CZ' : 'en-GB'
  const { data, error, notice, run } = useData<Family>('/api/school/my/family')

  return (
    <Page title="nav.family" error={data ? error : undefined} notice={notice}>
      {error && !data && <Text>{t('families.none')}</Text>}
      {data && (
        <>
          <Text>
            {data.name} · {data.email} · {data.phone}
          </Text>
          <Text size="sm">{t('families.photoHelp')}</Text>
          {data.students.map((student) => (
            <Stack key={student.id} gap={4}>
              <Text fw={700}>{student.name}</Text>
              <Text>
                {t('families.birthDate')}: {new Date(student.birth_date).toLocaleDateString(locale)}
              </Text>
              <Checkbox
                label={t('families.photo')}
                checked={student.photo}
                onChange={(event) => {
                  const photo = event.currentTarget.checked
                  void run(() => api(`/api/school/my/students/${student.id}/photo`, { photo }, 'PUT'))
                }}
              />
            </Stack>
          ))}
          <Anchor href="/api/school/my/download" download>
            {t('families.download')}
          </Anchor>
          <Text size="sm">{t('families.downloadHelp')}</Text>
        </>
      )}
    </Page>
  )
}
