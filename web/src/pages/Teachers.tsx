import { Button, Checkbox, Fieldset, Group, Stack, Text, TextInput } from '@mantine/core'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { useT, type Key } from '../i18n'
import { useData, type Run } from '../useData'
import { HoursForm, type Building, type Span } from './HoursForm'
import { Page } from './Page'

export interface Teacher {
  id: string
  email: string
  name: string
  active: boolean
  phone: string
  instruments: number[]
  groups: number[]
  hours: Span[]
}

interface Named {
  id: number
  name: string
}

interface Courses {
  instruments: Named[]
  groups: Named[]
}

export function Teachers() {
  const t = useT()
  const { data, error, notice, run } = useData<Teacher[]>('/api/school/teachers')
  const courses = useData<Courses>('/api/school/courses')
  const buildings = useData<Building[]>('/api/school/buildings')
  const [open, setOpen] = useState<string>()

  return (
    <Page title="nav.teachers" error={error ?? courses.error ?? buildings.error} notice={notice}>
      {data?.map((teacher) => (
        <Stack key={teacher.id} gap="xs">
          <Group>
            <Text fw={700}>{teacher.name}</Text>
            <Text>{teacher.email}</Text>
            {!teacher.active && <Text c="dimmed">{t('accounts.closed')}</Text>}
            <Button variant="subtle" onClick={() => setOpen(teacher.id)}>
              {t('edit')}
            </Button>
          </Group>
          {open === teacher.id && courses.data && buildings.data && (
            <Fieldset legend={teacher.name}>
              <Stack>
                <Details teacher={teacher} courses={courses.data} run={run} />
                <Text fw={700}>{t('teachers.hours')}</Text>
                <HoursForm
                  buildings={buildings.data}
                  hours={teacher.hours}
                  onSave={(hours) =>
                    void run(() => api(`/api/school/teachers/${teacher.id}/hours`, { hours }, 'PUT'))
                  }
                />
              </Stack>
            </Fieldset>
          )}
        </Stack>
      ))}
    </Page>
  )
}

function Details({ teacher, courses, run }: { teacher: Teacher; courses: Courses; run: Run }) {
  const t = useT()
  const [phone, setPhone] = useState(teacher.phone)
  const [chosen, setChosen] = useState({ instruments: teacher.instruments, groups: teacher.groups })

  function save(event: FormEvent) {
    event.preventDefault()
    void run(() => api(`/api/school/teachers/${teacher.id}`, { phone, ...chosen }, 'PUT'))
  }

  const boxes = (kind: 'instruments' | 'groups', label: Key) => (
    <Group>
      <Text w={140}>{t(label)}</Text>
      {courses[kind].map((course) => (
        <Checkbox
          key={course.id}
          label={course.name}
          checked={chosen[kind].includes(course.id)}
          onChange={(event) => {
            const checked = event.currentTarget.checked
            setChosen((all) => ({
              ...all,
              [kind]: checked ? [...all[kind], course.id] : all[kind].filter((id) => id !== course.id),
            }))
          }}
        />
      ))}
    </Group>
  )

  return (
    <form onSubmit={save}>
      <Stack gap="xs">
        <TextInput
          label={t('field.phone')}
          value={phone}
          onChange={(event) => setPhone(event.currentTarget.value)}
        />
        {boxes('instruments', 'teachers.instruments')}
        {boxes('groups', 'teachers.groups')}
        <Group>
          <Button type="submit">{t('teachers.saveSubjects')}</Button>
        </Group>
      </Stack>
    </form>
  )
}
