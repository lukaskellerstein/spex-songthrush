// The public application. No sign-in; the privacy notice comes before the send button.
import { Alert, Anchor, Button, Checkbox, Fieldset, Group, NativeSelect, Stack, Text, Textarea, TextInput, Title } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { errorKey, useLanguage, useT, type Key } from '../i18n'
import { useData } from '../useData'

interface Options {
  instruments: { id: number; name: string }[]
  groups: { id: number; name: string; min_age: number; max_age: number }[]
}

const EMPTY = {
  parent_name: '',
  email: '',
  phone: '',
  child_name: '',
  birth_date: '',
  course: '',
  times: '',
  plays: '',
}

export function Apply() {
  const t = useT()
  const language = useLanguage()
  const options = useData<Options>('/api/school/apply')
  const [form, setForm] = useState(EMPTY)
  const [days, setDays] = useState<number[]>([])
  const [seen, setSeen] = useState(false)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState<Key>()

  const field = (name: keyof typeof EMPTY) => ({
    value: form[name],
    onChange: (event: { currentTarget: { value: string } }) => {
      const value = event.currentTarget.value
      setForm((current) => ({ ...current, [name]: value }))
    },
  })

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!days.length) {
      setError('apply.chooseDay')
      return
    }
    setError(undefined)
    const { course, ...rest } = form
    const [kind, id] = course.split('-')
    try {
      await api('/api/school/apply', {
        ...rest,
        language,
        instrument_id: kind === 'instrument' ? Number(id) : null,
        group_id: kind === 'group' ? Number(id) : null,
        days,
        notice_seen: seen,
      })
      setSent(true)
    } catch (failure) {
      setError(errorKey(failure))
    }
  }

  return (
    <Stack>
      <Title order={2}>{t('apply.title')}</Title>
      {sent ? (
        <Alert color="green">{t('apply.sent')}</Alert>
      ) : (
        <form onSubmit={submit}>
          <Stack>
            <TextInput required label={t('apply.parentName')} {...field('parent_name')} />
            <TextInput required type="email" label={t('field.email')} {...field('email')} />
            <TextInput label={t('field.phone')} {...field('phone')} />
            <TextInput required label={t('apply.childName')} {...field('child_name')} />
            <TextInput required type="date" label={t('families.birthDate')} {...field('birth_date')} />
            <NativeSelect
              required
              label={t('apply.course')}
              data={[
                { value: '', label: t('timetable.choose') },
                ...(options.data?.instruments ?? []).map((i) => ({
                  value: `instrument-${i.id}`,
                  label: i.name,
                })),
                ...(options.data?.groups ?? []).map((g) => ({
                  value: `group-${g.id}`,
                  label: `${g.name} (${g.min_age}–${g.max_age})`,
                })),
              ]}
              {...field('course')}
            />
            <Fieldset legend={t('apply.days')}>
              <Group>
                {[0, 1, 2, 3, 4, 5, 6].map((day) => (
                  <Checkbox
                    key={day}
                    label={t(`weekday.${day}` as Key)}
                    checked={days.includes(day)}
                    onChange={(event) => {
                      const on = event.currentTarget.checked
                      setDays((all) => (on ? [...all, day].sort() : all.filter((d) => d !== day)))
                    }}
                  />
                ))}
              </Group>
            </Fieldset>
            <TextInput maxLength={1000} label={t('apply.times')} {...field('times')} />
            <Textarea maxLength={1000} label={t('apply.plays')} {...field('plays')} />
            <Fieldset legend={t('apply.noticeTitle')}>
              <Stack gap="xs">
                <Text size="sm">{t('apply.notice')}</Text>
                <Checkbox
                  required
                  label={t('apply.noticeSeen')}
                  checked={seen}
                  onChange={(event) => setSeen(event.currentTarget.checked)}
                />
              </Stack>
            </Fieldset>
            {(error ?? options.error) && <Alert color="red">{t((error ?? options.error)!)}</Alert>}
            <Button type="submit">{t('apply.send')}</Button>
          </Stack>
        </form>
      )}
      <Anchor component={Link} to="/">
        {t('apply.back')}
      </Anchor>
    </Stack>
  )
}
