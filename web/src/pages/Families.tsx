import { Button, Checkbox, Fieldset, Group, NativeSelect, Stack, Text, TextInput } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import { useData, type Run } from '../useData'
import { Page } from './Page'

export interface Student {
  id: number
  name: string
  birth_date: string
  photo: boolean
}

export interface Family {
  id: number
  email: string
  name: string
  phone: string
  language: 'cs' | 'en'
  left_on: string | null
  students: Student[]
}

export function Families() {
  const t = useT()
  const { data, error, notice, run } = useData<Family[]>('/api/school/families')
  const [open, setOpen] = useState<number | 'new'>()

  return (
    <Page title="nav.families" error={error} notice={notice}>
      <Group>
        <Button onClick={() => setOpen('new')}>{t('families.new')}</Button>
      </Group>
      {open === 'new' && <FamilyForm run={run} onAdded={() => setOpen(undefined)} />}
      {data?.map((family) => (
        <Stack key={family.id} gap="xs">
          <Group>
            <Text fw={700}>{family.name}</Text>
            <Text>
              {family.students
                .map((s) => `${s.name} (${t(s.photo ? 'families.photoYes' : 'families.photoNo')})`)
                .join(', ')}
            </Text>
            {family.left_on && (
              <Text c="dimmed">
                {t('families.left')} {family.left_on}
              </Text>
            )}
            <Button variant="subtle" onClick={() => setOpen(family.id)}>
              {t('edit')}
            </Button>
          </Group>
          {open === family.id && <FamilyForm family={family} run={run} />}
        </Stack>
      ))}
    </Page>
  )
}

interface StudentForm {
  id: number | null
  name: string
  birth_date: string
  photo: boolean
}

const NEW_STUDENT: StudentForm = { id: null, name: '', birth_date: '', photo: false }

function FamilyForm({ family, run, onAdded }: { family?: Family; run: Run; onAdded?: () => void }) {
  const t = useT()
  const [form, setForm] = useState({
    name: family?.name ?? '',
    email: family?.email ?? '',
    phone: family?.phone ?? '',
    language: family?.language ?? 'cs',
    left_on: family?.left_on ?? '',
  })
  const [students, setStudents] = useState<StudentForm[]>(family?.students ?? [NEW_STUDENT])

  async function save(event: FormEvent) {
    event.preventDefault()
    const body = { ...form, left_on: form.left_on || null, students }
    const saved = await run(async () => {
      if (!family) return api('/api/school/families', body)
      const next = await api<Family>(`/api/school/families/${family.id}`, body, 'PUT')
      setStudents(next.students) // new students have their ids now
    })
    if (saved) onAdded?.()
  }

  const field = (name: keyof typeof form) => ({
    value: form[name],
    onChange: (event: { currentTarget: { value: string } }) => {
      const value = event.currentTarget.value
      setForm((current) => ({ ...current, [name]: value }))
    },
  })

  function change(index: number, values: Partial<StudentForm>) {
    setStudents((all) => all.map((s, i) => (i === index ? { ...s, ...values } : s)))
  }

  return (
    <form onSubmit={save}>
      <Fieldset legend={family?.name ?? t('families.new')}>
        <Stack gap="xs">
          <Group align="flex-end">
            <TextInput required label={t('families.contact')} {...field('name')} />
            <TextInput required type="email" label={t('families.email')} {...field('email')} />
            <TextInput label={t('field.phone')} {...field('phone')} />
            <NativeSelect
              label={t('families.language')}
              data={[
                { value: 'cs', label: 'Česky' },
                { value: 'en', label: 'English' },
              ]}
              {...field('language')}
            />
            <TextInput type="date" label={t('families.leftOn')} {...field('left_on')} />
          </Group>
          <Text fw={700}>{t('families.students')}</Text>
          {students.map((student, index) => (
            <Group key={student.id ?? `new-${index}`} align="flex-end">
              <TextInput
                required
                label={t('families.studentName')}
                value={student.name}
                onChange={(event) => change(index, { name: event.currentTarget.value })}
              />
              <TextInput
                required
                type="date"
                label={t('families.birthDate')}
                value={student.birth_date}
                onChange={(event) => change(index, { birth_date: event.currentTarget.value })}
              />
              <Checkbox
                label={t('families.photo')}
                checked={student.photo}
                onChange={(event) => change(index, { photo: event.currentTarget.checked })}
              />
            </Group>
          ))}
          <Group>
            <Button variant="subtle" onClick={() => setStudents((all) => [...all, NEW_STUDENT])}>
              {t('families.addStudent')}
            </Button>
            <Button type="submit">{t(family ? 'save' : 'add')}</Button>
          </Group>
        </Stack>
      </Fieldset>
    </form>
  )
}
