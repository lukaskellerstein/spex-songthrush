import { MantineProvider } from '@mantine/core'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../src/App'
import type { Role } from '../src/api'

function server(role: Role | null) {
  const fetch = vi.fn(async (path: string) => {
    if (path === '/api/identity/me') {
      return role
        ? Response.json({ id: '1', name: 'Alex', role })
        : Response.json({ detail: 'not_signed_in' }, { status: 401 })
    }
    if (path === '/api/identity/staff') return Response.json([])
    return new Response(null, { status: 202 })
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

function open(path: string) {
  render(
    <MantineProvider>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </MantineProvider>,
  )
}

const menu = () =>
  screen
    .getAllByRole('link')
    .map((link) => link.textContent)
    .filter(Boolean)

afterEach(() => {
  cleanup()
  window.localStorage.clear()
  vi.unstubAllGlobals()
})

describe('A8 each role sees only its own screens', () => {
  const menus: [Role, string[]][] = [
    [
      'director',
      [
        'Přehled',
        'Účty kanceláře',
        'Účty učitelů',
        'Čísla školy',
        'Rozvrh',
        'Zrušené hodiny',
        'Koncerty',
        'Přihlášky',
        'Další pololetí',
        'Faktury',
        'Platby',
        'Mzdy učitelů',
        'Půjčovna nástrojů',
        'Rodiny',
        'Napsat rodičům',
        'Učitelé',
        'Budovy a učebny',
        'Školní roky',
        'Kurzy',
        'Ceník',
        'Sazby učitelů',
      ],
    ],
    [
      'office',
      ['Přehled', 'Účty učitelů', 'Čísla školy', 'Rozvrh', 'Zrušené hodiny', 'Koncerty', 'Přihlášky', 'Další pololetí', 'Faktury', 'Platby', 'Mzdy učitelů', 'Půjčovna nástrojů', 'Rodiny', 'Napsat rodičům', 'Učitelé', 'Budovy a učebny', 'Školní roky', 'Kurzy'],
    ],
    ['teacher', ['Přehled', 'Můj rozvrh', 'Docházka', 'Náhradní termíny', 'Moje hodiny']],
    ['parent', ['Přehled', 'Rozvrh', 'Koncerty', 'Náhradní hodiny', 'Nabídky', 'Potvrzení míst', 'Faktury', 'Naše rodina', 'Zprávy']],
  ]

  it.each(menus)('a8 menu of the %s', async (role, expected) => {
    server(role)
    open('/')
    await screen.findByRole('heading', { name: /Alex/ })
    expect(menu()).toEqual(expected)
  })

  it.each(['teacher', 'parent', 'office'] as Role[])(
    'a8 the %s cannot open the office accounts by address',
    async (role) => {
      const fetch = server(role)
      open('/accounts/office')
      await screen.findByText('Na tuto stránku nemáte přístup.')
      expect(fetch).not.toHaveBeenCalledWith('/api/identity/staff', expect.anything())
    },
  )
})

describe('A9 languages', () => {
  it('a9 a parent switches between Czech and English', async () => {
    const fetch = server(null)
    open('/')
    await screen.findByRole('heading', { name: 'Přihlášení pro rodiče' })

    await userEvent.click(screen.getByText('English'))
    screen.getByRole('heading', { name: 'Sign-in for parents' })
    await userEvent.type(screen.getByLabelText(/^Email/), 'rodic@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Send the link' }))
    await screen.findByText(/If we know this email/)
    expect(fetch).toHaveBeenLastCalledWith(
      '/api/identity/parent-link',
      expect.objectContaining({
        body: JSON.stringify({ email: 'rodic@example.com', language: 'en' }),
      }),
    )

    await userEvent.click(screen.getByText('Česky'))
    screen.getByRole('heading', { name: 'Přihlášení pro rodiče' })
  })

  it('a9 a signed-in parent keeps the chosen language', async () => {
    window.localStorage.setItem('songthrush.language', 'en')
    server('parent')
    open('/')
    await screen.findByRole('heading', { name: 'Hello, Alex' })
    screen.getByRole('button', { name: 'Sign out' })
    await userEvent.click(screen.getByText('Česky'))
    screen.getByRole('heading', { name: 'Dobrý den, Alex' })
  })

  it.each(['director', 'office', 'teacher'] as Role[])(
    'a9 the %s screens are Czech, whatever was chosen before',
    async (role) => {
      window.localStorage.setItem('songthrush.language', 'en')
      server(role)
      open('/')
      await screen.findByRole('heading', { name: 'Dobrý den, Alex' })
      screen.getByRole('button', { name: 'Odhlásit se' })
      expect(screen.queryByText('English')).toBeNull()
    },
  )

  it('a9 the staff sign-in is Czech', async () => {
    window.localStorage.setItem('songthrush.language', 'en')
    server(null)
    open('/staff')
    await screen.findByRole('heading', { name: 'Přihlášení pro zaměstnance' })
    expect(screen.queryByText('English')).toBeNull()
  })
})
