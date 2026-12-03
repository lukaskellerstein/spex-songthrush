import { AppShell, Button, Container, Group, NavLink, SegmentedControl, Text } from '@mantine/core'
import { useEffect, useState } from 'react'
import { Link, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { api, type Me } from './api'
import { LanguageContext, storedLanguage, storeLanguage, useT, type Language } from './i18n'
import { Apply } from './pages/Apply'
import { ParentSignIn, SignInLink, StaffSignIn } from './pages/SignIn'
import { canSee, SCREENS } from './screens'

export function App() {
  // undefined: not asked yet. null: signed out.
  const [me, setMe] = useState<Me | null | undefined>(undefined)
  const [chosen, setChosen] = useState<Language>(storedLanguage)
  const { pathname } = useLocation()
  const navigate = useNavigate()

  useEffect(() => {
    api<Me>('/api/identity/me').then(setMe, () => setMe(null))
  }, [])

  const staff = me ? me.role !== 'parent' : pathname === '/staff'
  const language: Language = staff ? 'cs' : chosen

  useEffect(() => {
    document.documentElement.lang = language
  }, [language])

  function choose(value: string) {
    storeLanguage(value as Language)
    setChosen(value as Language)
  }

  function signedIn(next: Me) {
    setMe(next)
    navigate('/', { replace: true })
  }

  async function signOut() {
    const next = staff ? '/staff' : '/'
    await api('/api/identity/logout', undefined, 'POST')
    setMe(null)
    navigate(next)
  }

  const switcher = staff ? null : (
    <SegmentedControl
      aria-label={language === 'cs' ? 'Jazyk' : 'Language'}
      value={language}
      onChange={choose}
      data={[
        { value: 'cs', label: 'Česky' },
        { value: 'en', label: 'English' },
      ]}
    />
  )

  return (
    <LanguageContext.Provider value={language}>
      {me === undefined ? null : pathname === '/signin' || me === null ? (
        <Container size="xs" py="xl">
          <Group justify="space-between" mb="lg">
            <Text fw={700}>Songthrush</Text>
            {switcher}
          </Group>
          <Routes>
            <Route path="/" element={<ParentSignIn />} />
            <Route path="/apply" element={<Apply />} />
            <Route path="/staff" element={<StaffSignIn onSignedIn={signedIn} />} />
            <Route path="/signin" element={<SignInLink onSignedIn={signedIn} />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Container>
      ) : (
        <Shell me={me} switcher={switcher} onSignOut={signOut} />
      )}
    </LanguageContext.Provider>
  )
}

function Shell(props: { me: Me; switcher: React.ReactNode; onSignOut: () => void }) {
  const { me, switcher, onSignOut } = props
  const t = useT()
  const { pathname } = useLocation()

  return (
    <AppShell header={{ height: 60 }} navbar={{ width: 220, breakpoint: 0 }} padding="md">
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Text fw={700}>Songthrush</Text>
          <Group>
            {switcher}
            <Text>{me.name}</Text>
            <Button variant="subtle" onClick={onSignOut}>
              {t('nav.signOut')}
            </Button>
          </Group>
        </Group>
      </AppShell.Header>
      <AppShell.Navbar p="xs">
        {SCREENS.filter((screen) => canSee(me.role, screen)).map((screen) => (
          <NavLink
            key={screen.path}
            component={Link}
            to={screen.path}
            label={t(screen.label)}
            active={pathname === screen.path}
          />
        ))}
      </AppShell.Navbar>
      <AppShell.Main>
        <Routes>
          {SCREENS.map((screen) => (
            <Route
              key={screen.path}
              path={screen.path}
              element={canSee(me.role, screen) ? screen.render(me) : <Text>{t('noAccess')}</Text>}
            />
          ))}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AppShell.Main>
    </AppShell>
  )
}
