import { Alert, Button, NativeSelect, Stack, Textarea, TextInput } from '@mantine/core'
import { useEffect, useState, type FormEvent } from 'react'
import { api } from '../api'
import { errorKey, useT, type Key } from '../i18n'
import { Page } from './Page'

interface Named {
  id: number | string
  name: string
}

type Audience = 'school' | 'teacher' | 'instrument' | 'group'

export function WriteParents() {
  const t = useT()
  const [lists, setLists] = useState<Record<Exclude<Audience, 'school'>, Named[]>>({
    teacher: [],
    instrument: [],
    group: [],
  })
  const [audience, setAudience] = useState<Audience>('school')
  const [chosen, setChosen] = useState('')
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const [sending, setSending] = useState(false)
  const [sent, setSent] = useState<number>()
  const [error, setError] = useState<Key>()

  useEffect(() => {
    Promise.all([
      api<Named[]>('/api/school/teachers'),
      api<{ instruments: Named[]; groups: Named[] }>('/api/school/courses'),
    ]).then(
      ([teacher, courses]) =>
        setLists({ teacher, instrument: courses.instruments, group: courses.groups }),
      (failure) => setError(errorKey(failure)),
    )
  }, [])

  async function send(event: FormEvent) {
    event.preventDefault()
    setError(undefined)
    setSent(undefined)
    setSending(true)
    try {
      const reply = await api<{ families: number }>('/api/school/office-emails', {
        audience,
        teacher_id: audience === 'teacher' ? chosen : null,
        course_id: audience === 'instrument' || audience === 'group' ? Number(chosen) : null,
        subject,
        body,
      })
      setSent(reply.families)
      setSubject('')
      setBody('')
    } catch (failure) {
      setError(errorKey(failure))
    } finally {
      setSending(false)
    }
  }

  return (
    <Page title="nav.write" error={error}>
      {sent !== undefined && (
        <Alert color="green">
          {t('write.sent')} {sent}
        </Alert>
      )}
      <form onSubmit={send}>
        <Stack>
          <NativeSelect
            label={t('write.to')}
            value={audience}
            onChange={(event) => {
              setAudience(event.currentTarget.value as Audience)
              setChosen('')
            }}
            data={(['school', 'teacher', 'instrument', 'group'] as const).map((value) => ({
              value,
              label: t(`write.${value}`),
            }))}
          />
          {audience !== 'school' && (
            <NativeSelect
              required
              label={t('write.which')}
              value={chosen}
              onChange={(event) => setChosen(event.currentTarget.value)}
              data={[
                { value: '', label: t('timetable.choose') },
                ...lists[audience].map((item) => ({ value: String(item.id), label: item.name })),
              ]}
            />
          )}
          <TextInput
            required
            label={t('write.subject')}
            value={subject}
            onChange={(event) => setSubject(event.currentTarget.value)}
          />
          <Textarea
            required
            autosize
            minRows={6}
            label={t('write.body')}
            value={body}
            onChange={(event) => setBody(event.currentTarget.value)}
          />
          <Button type="submit" loading={sending}>
            {t('write.send')}
          </Button>
        </Stack>
      </form>
    </Page>
  )
}
