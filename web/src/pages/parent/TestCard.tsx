import { Link, useParams } from 'react-router-dom'
import { PublicShell } from '../../components/layout'
import { ActionButton, Load, Note, Page } from '../../components/ui'
import { api } from '../../lib/api'
import { homeOf, useAuth } from '../../lib/auth'
import { money } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import { useLang } from '../../lib/i18n'
import { ParentSignIn } from '../public/SignIn'

function Session({ id }: { id: string }) {
  const { t, lang } = useLang()
  const session = useGet<{ amount: number; number: string; status: string; test: boolean }>(`billing/family/card/${encodeURIComponent(id)}`)
  const finish = (outcome: 'pay' | 'decline') => async () => {
    await api.post(`billing/family/card/${encodeURIComponent(id)}/test-result`, { outcome })
    session.reload()
  }
  return (
    <Page title={t('Platba kartou', 'Card payment')}>
      <p className="test-mode">{t('ZKUŠEBNÍ REŽIM – žádné peníze se neposílají', 'TEST MODE – no money moves')}</p>
      <Load of={session}>
        {(data) => (
          <div className="card">
            <dl className="facts">
              <dt>{t('Faktura', 'Invoice')}</dt>
              <dd>{data.number}</dd>
              <dt>{t('Částka', 'Amount')}</dt>
              <dd>
                <strong>{money(data.amount, lang)}</strong>
              </dd>
            </dl>
            {data.status === 'open' ? (
              <div className="buttons">
                <ActionButton kind="primary" action={finish('pay')}>
                  {t('Zaplatit', 'Pay')}
                </ActionButton>
                <ActionButton kind="danger" action={finish('decline')}>
                  {t('Odmítnout platbu', 'Decline')}
                </ActionButton>
              </div>
            ) : data.status === 'paid' ? (
              <Note kind="ok">{t('Zaplaceno (zkušebně).', 'Paid (test).')}</Note>
            ) : (
              <Note kind="warn">{t('Platba byla odmítnuta. Faktura zůstává nezaplacená.', 'The payment was declined. The invoice is still unpaid.')}</Note>
            )}
            <p>
              <Link to="/portal/invoices">{t('Zpět na faktury', 'Back to invoices')}</Link>
            </p>
          </div>
        )}
      </Load>
    </Page>
  )
}

export function TestCardPage() {
  const { sessionId } = useParams()
  const { me } = useAuth()
  return (
    <PublicShell>
      {me?.role === 'parent' ? (
        <Session id={sessionId ?? ''} />
      ) : me ? (
        <p>
          <Link to={homeOf(me.role)}>Zpět</Link>
        </p>
      ) : (
        <ParentSignIn />
      )}
    </PublicShell>
  )
}
