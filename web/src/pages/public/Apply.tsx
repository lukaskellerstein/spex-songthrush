import { ApplicationForm } from '../../components/ApplicationForm'
import { PublicShell } from '../../components/layout'
import { Page } from '../../components/ui'
import { useLang } from '../../lib/i18n'

export function ApplyPage() {
  const { t } = useLang()
  return (
    <PublicShell>
      <Page
        title={t('Přihláška do hudební školy', 'Apply to the music school')}
        intro={t(
          'Songthrush, hudební škola v Brně. Vyplňte přihlášku a ozveme se vám.',
          'Songthrush, a music school in Brno. Fill in the form and we will get in touch.',
        )}
      >
        <ApplicationForm />
      </Page>
    </PublicShell>
  )
}
