import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { PublicShell } from '../../components/layout'
import { Field, Form, Note, Page } from '../../components/ui'
import { api } from '../../lib/api'
import { homeOf, useAuth } from '../../lib/auth'
import { useLang } from '../../lib/i18n'
import type { Me } from '../../lib/types'

/** Parents: no password, only a one-time link by email. */
export function ParentSignIn() {
  const { t, lang } = useLang()
  const [sentTo, setSentTo] = useState<string | null>(null)
  return (
    <Page title={t('Přihlášení pro rodiče', 'Sign in for parents')}>
      {sentTo ? (
        <Note kind="ok">
          <p>
            {t(
              `Pokud adresu ${sentTo} známe, poslali jsme na ni odkaz pro přihlášení. Platí 30 minut a jen jednou.`,
              `If we know the address ${sentTo}, we have sent a sign-in link to it. It works once, for 30 minutes.`,
            )}
          </p>
          <button type="button" onClick={() => setSentTo(null)}>
            {t('Poslat znovu', 'Send again')}
          </button>
        </Note>
      ) : (
        <>
          <p>
            {t(
              'Zadejte svůj e-mail. Pošleme vám odkaz, kterým se přihlásíte. Žádné heslo nepotřebujete.',
              'Enter your email. We will send you a link that signs you in. You need no password.',
            )}
          </p>
          <Form
            submit={t('Poslat odkaz', 'Send me the link')}
            onSubmit={async (v) => {
              await api.post('identity/auth/link', { email: v.text('email'), language: lang })
              setSentTo(v.text('email'))
            }}
          >
            <Field label="E-mail">
              <input name="email" type="email" required autoComplete="email" maxLength={200} />
            </Field>
          </Form>
        </>
      )}
      <p>
        {t('Chcete se u nás učit?', 'Would you like to learn with us?')}{' '}
        <Link to="/apply">{t('Pošlete přihlášku', 'Send an application')}</Link>
      </p>
      <p className="muted">
        <Link to="/staff">{t('Přihlášení pro učitele a kancelář', 'Sign in for teachers and office (in Czech)')}</Link>
      </p>
    </Page>
  )
}

export function SignInPage() {
  const { me } = useAuth()
  if (me) return <Navigate to={homeOf(me.role)} replace />
  return (
    <PublicShell>
      <ParentSignIn />
    </PublicShell>
  )
}

/** The page behind the emailed link. A button, so that link scanners do not use the link up. */
export function VerifyPage() {
  const { t, setLang } = useLang()
  const { setMe } = useAuth()
  const navigate = useNavigate()
  const [token] = useState(() => window.location.hash.slice(1))
  return (
    <PublicShell>
      <Page title={t('Dokončení přihlášení', 'Finish signing in')}>
        {token ? (
          <>
            <p>{t('Klepnutím na tlačítko se přihlásíte.', 'Press the button to sign in.')}</p>
            <Form
              submit={t('Přihlásit se', 'Sign in')}
              onSubmit={async () => {
                const me = await api.post<Me>('identity/auth/link/verify', { token })
                setLang(me.language)
                setMe(me)
                navigate('/portal', { replace: true })
              }}
            />
          </>
        ) : (
          <Note kind="error">
            {t('V odkazu něco chybí. Otevřete ho prosím celý z e-mailu.', 'The link is incomplete. Please open the whole link from the email.')}
          </Note>
        )}
        <p>
          <Link to="/signin">{t('Poslat nový odkaz', 'Send a new link')}</Link>
        </p>
      </Page>
    </PublicShell>
  )
}

export function StaffSignInPage() {
  const { me, setMe } = useAuth()
  if (me) return <Navigate to={homeOf(me.role)} replace />
  return (
    <PublicShell czech>
      <Page title="Přihlášení pro učitele a kancelář">
        <Form
          submit="Přihlásit se"
          onSubmit={async (v) => {
            setMe(await api.post<Me>('identity/auth/login', { email: v.text('email'), password: v.data.get('password') }))
          }}
        >
          <Field label="E-mail">
            <input name="email" type="email" required autoComplete="username" />
          </Field>
          <Field label="Heslo">
            <input name="password" type="password" required autoComplete="current-password" />
          </Field>
        </Form>
        <p className="muted">Zapomenuté heslo učiteli nastaví kancelář, kanceláři ředitel.</p>
      </Page>
    </PublicShell>
  )
}
