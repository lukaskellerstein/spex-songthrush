import { ActionButton, Card, Check, Field, Form, Load, Page } from '../../components/ui'
import { api } from '../../lib/api'
import { fmtDate, today } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import { useLang } from '../../lib/i18n'
import { usePortal } from './context'

type Choices = Record<'place_offers' | 'lesson_email' | 'lesson_sms' | 'makeup_email' | 'announcements', boolean>

function MessageChoices() {
  const { t } = useLang()
  const choices = useGet<Choices>('messages/preferences')
  const labels: Record<keyof Choices, string> = {
    place_offers: t('E-maily o zkušebních hodinách, nabídkách míst a pokračování', 'Emails about trial lessons, offered places and continuing'),
    lesson_email: t('E-maily o zrušených a přesunutých lekcích', 'Emails about cancelled and moved lessons'),
    lesson_sms: t('SMS, když je lekce zrušena týž den', 'Text message when a lesson is cancelled on the same day'),
    makeup_email: t('E-maily o objednaných náhradních hodinách', 'Emails about booked make-up lessons'),
    announcements: t('Oznámení školy', 'Announcements from the school'),
  }
  return (
    <Card title={t('Které zprávy chcete dostávat', 'Which messages you get')}>
      <p>{t('Faktury, připomínky plateb a přihlašovací odkazy chodí vždy.', 'Invoices, payment reminders and sign-in links are always sent.')}</p>
      <Load of={choices}>
        {(data) => (
          <Form
            submit={t('Uložit volby', 'Save choices')}
            onSubmit={async (v) => {
              const body = Object.fromEntries(Object.keys(labels).map((key) => [key, v.checked(key)]))
              await api.put('messages/preferences', body)
              choices.reload()
              return t('Uloženo.', 'Saved.')
            }}
          >
            {(Object.keys(labels) as (keyof Choices)[]).map((key) => (
              <Check key={key} name={key} label={labels[key]} defaultChecked={data[key]} />
            ))}
          </Form>
        )}
      </Load>
    </Card>
  )
}

async function downloadEverything() {
  const services = ['identity', 'school', 'billing', 'messages'] as const
  const parts = await Promise.all(services.map((s) => api.get<unknown>(`${s}/export/me`)))
  const all = Object.fromEntries(services.map((s, i) => [s, parts[i]]))
  const url = URL.createObjectURL(new Blob([JSON.stringify(all, null, 2)], { type: 'application/json' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `songthrush-data-${today()}.json`
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

export function ParentSettings() {
  const { t, lang, setLang } = useLang()
  const { portal, reload } = usePortal()
  const f = portal.family
  return (
    <Page title={t('Nastavení a údaje', 'Settings and data')}>
      <Card title={t('Váš profil', 'Your profile')}>
        <p>
          {f.name} · {f.email}
          <br />
          <span className="muted">{t('Jméno a e-mail změní kancelář.', 'The office can change your name and email.')}</span>
        </p>
        <Form
          key={f.language}
          submit={t('Uložit', 'Save')}
          onSubmit={async (v) => {
            const language = v.text('language') as 'cs' | 'en'
            await api.patch('school/family', { phone: v.text('phone'), address: v.text('address'), language })
            setLang(language)
            reload()
            return language === 'cs' ? 'Uloženo.' : 'Saved.'
          }}
        >
          <Field label={t('Telefon', 'Phone')}>
            <input name="phone" type="tel" defaultValue={f.phone} maxLength={50} autoComplete="tel" />
          </Field>
          <Field label={t('Adresa (tiskne se na faktury)', 'Address (printed on invoices)')}>
            <input name="address" defaultValue={f.address} maxLength={300} autoComplete="street-address" />
          </Field>
          <Field label={t('Jazyk', 'Language')}>
            <select name="language" defaultValue={f.language}>
              <option value="cs">Česky</option>
              <option value="en">English</option>
            </select>
          </Field>
        </Form>
      </Card>

      <Card title={t('Fotografie z koncertů', 'Photos at concerts')}>
        <p>{t('Smíme na našich koncertech fotografovat vaše dítě?', 'May we take photos of your child at our concerts?')}</p>
        <ul className="list">
          {portal.children.map((c) => (
            <li key={c.id}>
              <p>
                <strong>{c.name}</strong> ({t('nar.', 'born')} {fmtDate(c.birth_date, lang)}):{' '}
                {c.photo_consent === null
                  ? t('neodpovězeno (bereme jako ne)', 'not answered (treated as no)')
                  : c.photo_consent
                    ? t('ano', 'yes')
                    : t('ne', 'no')}
              </p>
              <div className="buttons">
                {[true, false].map((value) => (
                  <ActionButton
                    key={String(value)}
                    kind={c.photo_consent === value ? 'primary' : undefined}
                    action={async () => {
                      await api.patch(`school/family/children/${c.id}`, { photo_consent: value })
                      reload()
                    }}
                  >
                    {value ? t('Ano, smíte', 'Yes, you may') : t('Ne', 'No')}
                  </ActionButton>
                ))}
              </div>
            </li>
          ))}
        </ul>
      </Card>

      <MessageChoices />

      <Card title={t('Vaše údaje', 'Your data')}>
        <p>{t('Stáhněte si všechny údaje, které o vaší rodině uchováváme, v jednom souboru.', 'Download all the data we keep about your family in one file.')}</p>
        <ActionButton action={downloadEverything}>{t('Stáhnout všechny údaje', 'Download all our data')}</ActionButton>
      </Card>
    </Page>
  )
}
