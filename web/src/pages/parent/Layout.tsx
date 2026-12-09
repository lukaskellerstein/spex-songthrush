import { useEffect, useRef } from 'react'
import { Outlet } from 'react-router-dom'
import { LanguageSwitch, Shell } from '../../components/layout'
import { Load, useAction } from '../../components/ui'
import { api } from '../../lib/api'
import { useGet } from '../../lib/hooks'
import { useLang } from '../../lib/i18n'
import type { Portal } from '../../lib/types'
import type { PortalContext } from './context'

export function ParentLayout() {
  const { t, setLang } = useLang()
  const portal = useGet<Portal>('school/family')
  const save = useAction()
  const adopted = useRef(false)

  // The saved choice of the family wins when the portal opens.
  useEffect(() => {
    if (portal.data && !adopted.current) {
      adopted.current = true
      setLang(portal.data.family.language)
    }
  }, [portal.data, setLang])

  function saveLanguage(language: 'cs' | 'en') {
    const family = portal.data?.family
    if (!family) return
    void save.run(async () => {
      await api.patch('school/family', { phone: family.phone, address: family.address, language })
      portal.reload()
    })
  }

  const waiting = (portal.data?.offers.length ?? 0) + (portal.data?.continuations.filter((c) => c.open).length ?? 0)

  return (
    <Shell
      tools={<LanguageSwitch onChange={saveLanguage} />}
      nav={[
        {
          links: [
            ['/portal', t('Přehled', 'Overview')],
            ['/portal/lessons', t('Lekce', 'Lessons')],
            ['/portal/makeup', t('Náhradní hodiny', 'Make-up lessons')],
            ['/portal/offers', `${t('Nabídky a přihlášky', 'Offers and applications')}${waiting ? ` (${waiting})` : ''}`],
            ['/portal/invoices', t('Faktury a nástroje', 'Invoices and instruments')],
            ['/portal/concerts', t('Koncerty', 'Concerts')],
            ['/portal/summer-course', t('Letní kurz', 'Summer course')],
            ['/portal/prices', t('Ceník', 'Price list')],
            ['/portal/settings', t('Nastavení a údaje', 'Settings and data')],
          ],
        },
      ]}
    >
      {save.feedback}
      <Load of={portal}>
        {(data) => <Outlet context={{ portal: data, reload: portal.reload } satisfies PortalContext} />}
      </Load>
    </Shell>
  )
}
