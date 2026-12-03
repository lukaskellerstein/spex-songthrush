import { api } from '../api'
import { useData } from '../useData'
import { HoursForm, type Building } from './HoursForm'
import { Page } from './Page'
import type { Teacher } from './Teachers'

export function MyHours() {
  const { data, error, notice, run } = useData<{ teacher: Teacher; buildings: Building[] }>(
    '/api/school/my/teaching',
  )

  return (
    <Page title="nav.myHours" error={error} notice={notice}>
      {data && (
        <HoursForm
          buildings={data.buildings}
          hours={data.teacher.hours}
          onSave={(hours) => void run(() => api('/api/school/my/hours', { hours }, 'PUT'))}
        />
      )}
    </Page>
  )
}
