import { PublicShell } from '../../components/layout'
import { Load, Page, Table } from '../../components/ui'
import { PRICE_CODES, money } from '../../lib/format'
import { useGet } from '../../lib/hooks'
import { useLang } from '../../lib/i18n'

export function PriceList() {
  const { t, lang } = useLang()
  const prices = useGet<{ school_year: string | null; prices: Record<string, number> }>('billing/public/prices')
  return (
    <Page title={t('Ceník', 'Price list')}>
      <Load of={prices}>
        {(data) => (
          <>
            {data.school_year && (
              <p>
                {t('Školní rok', 'School year')} {data.school_year}. {t('Ceny za jedno pololetí.', 'Prices for one term.')}
              </p>
            )}
            <Table
              head={[t('Co', 'What'), t('Cena', 'Price')]}
              empty={t('Ceník ještě připravujeme.', 'The price list is not ready yet.')}
            >
              {Object.keys(PRICE_CODES)
                .filter((code) => data.prices[code] !== undefined)
                .map((code) => (
                  <tr key={code}>
                    <td>{PRICE_CODES[code]![lang]}</td>
                    <td className="num">{money(data.prices[code]!, lang)}</td>
                  </tr>
                ))}
            </Table>
            <ul>
              <li>
                {t(
                  'Druhé a každé další dítě z rodiny má slevu: 15 % na kurzy i na půjčovné za nástroj od pololetí začínajícího 1. 2. 2027, dříve 10 % jen na kurzy.',
                  'The second and every next child of a family gets a discount: 15 % off courses and instrument rent for terms starting from 1 February 2027, before that 10 % off courses only.',
                )}
              </li>
              <li>
                {t(
                  'Kdo začne během pololetí, platí jen za zbývající lekce.',
                  'A student who starts during a term pays only for the lessons that are left.',
                )}
              </li>
              <li>{t('Zkušební hodina je zdarma.', 'The trial lesson is free.')}</li>
            </ul>
          </>
        )}
      </Load>
    </Page>
  )
}

export function PricesPage() {
  return (
    <PublicShell>
      <PriceList />
    </PublicShell>
  )
}
