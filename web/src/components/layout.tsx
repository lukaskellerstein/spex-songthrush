import { useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useLang } from '../lib/i18n'
import type { Portal } from '../lib/types'

export interface NavGroup {
  title?: string
  links: [to: string, label: string][]
}

export function LanguageSwitch({ onChange }: { onChange?: (lang: 'cs' | 'en') => void }) {
  const { lang, setLang } = useLang()
  return (
    <div className="lang" role="group" aria-label={lang === 'cs' ? 'Jazyk' : 'Language'}>
      {(['cs', 'en'] as const).map((code) => (
        <button
          key={code}
          type="button"
          lang={code}
          aria-pressed={lang === code}
          onClick={() => {
            setLang(code)
            onChange?.(code)
          }}
        >
          {code === 'cs' ? 'Česky' : 'English'}
        </button>
      ))}
    </div>
  )
}

export function Shell({ nav, tools, children }: { nav: NavGroup[]; tools?: ReactNode; children: ReactNode }) {
  const { t } = useLang()
  const { me, signOut } = useAuth()
  const location = useLocation()
  const [openAt, setOpenAt] = useState<string | null>(null)
  const open = openAt === location.pathname

  return (
    <div className="shell">
      <a className="skip" href="#main">
        {t('Přejít na obsah', 'Skip to content')}
      </a>
      <header className="top">
        <Link to="/" className="brand">
          Songthrush
        </Link>
        <button
          type="button"
          className="menu-button"
          aria-expanded={open}
          aria-controls="nav"
          onClick={() => setOpenAt(open ? null : location.pathname)}
        >
          ☰ {t('Nabídka', 'Menu')}
        </button>
        <div className="top-tools">
          {tools}
          {me && (
            <>
              <span className="who">{me.name}</span>
              <button type="button" onClick={() => void signOut()}>
                {t('Odhlásit se', 'Sign out')}
              </button>
            </>
          )}
        </div>
      </header>
      <div className="body">
        <nav id="nav" className={open ? 'nav open' : 'nav'} aria-label={t('Hlavní nabídka', 'Main menu')}>
          {nav.map((group, i) => (
            <div key={i}>
              {group.title && <p className="nav-title">{group.title}</p>}
              <ul>
                {group.links.map(([to, label]) => (
                  <li key={to}>
                    <NavLink to={to} end={to.split('/').length <= 2} onClick={() => setOpenAt(null)}>
                      {label}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <main id="main" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  )
}

export function PublicShell({ children, czech }: { children: ReactNode; czech?: boolean }) {
  const { t } = useLang()
  const { me } = useAuth()
  // A signed-in parent's choice is kept, wherever it is made.
  function saveForParent(language: 'cs' | 'en') {
    if (me?.role !== 'parent') return
    void api
      .get<Portal>('school/family')
      .then(({ family }) => api.patch('school/family', { phone: family.phone, address: family.address, language }))
      .catch(() => {})
  }
  return (
    <div className="public">
      <header className="top">
        <Link to="/" className="brand">
          Songthrush
        </Link>
        <nav className="public-nav" aria-label={t('Hlavní nabídka', 'Main menu')}>
          <NavLink to="/apply">{t('Přihláška', 'Apply')}</NavLink>
          <NavLink to="/prices">{t('Ceník', 'Prices')}</NavLink>
          <NavLink to="/signin">{t('Přihlásit se', 'Sign in')}</NavLink>
        </nav>
        <div className="top-tools">{!czech && <LanguageSwitch onChange={saveForParent} />}</div>
      </header>
      <main id="main" tabIndex={-1}>
        {children}
      </main>
    </div>
  )
}
