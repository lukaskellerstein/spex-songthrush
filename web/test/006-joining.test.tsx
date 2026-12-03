// Spec 006 Joining the school.
import { MantineProvider } from '@mantine/core'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../src/App'

afterEach(() => {
  cleanup()
  window.localStorage.clear()
  vi.unstubAllGlobals()
})

describe('A1 a parent applies without signing in', () => {
  it('a1 sees the privacy notice before sending, in Czech or English', async () => {
    window.localStorage.setItem('songthrush.language', 'en')
    const fetch = vi.fn(async (path: string, init?: RequestInit) => {
      if (path === '/api/identity/me') return new Response('{}', { status: 401 })
      if (init?.method === 'POST') return new Response(null, { status: 202 })
      return Response.json({ instruments: [{ id: 2, name: 'Housle' }], groups: [] })
    })
    vi.stubGlobal('fetch', fetch)
    render(
      <MantineProvider>
        <MemoryRouter initialEntries={['/apply']}>
          <App />
        </MemoryRouter>
      </MantineProvider>,
    )

    await screen.findByRole('option', { name: 'Housle' })
    screen.getByText(/The school has to supply this text/)
    await userEvent.click(screen.getByText('Česky'))
    screen.getByText(/Tento text musí dodat škola/)
    await userEvent.click(screen.getByText('English'))

    await userEvent.type(screen.getByLabelText(/^Your name/), 'Petra')
    await userEvent.type(screen.getByLabelText(/^Email/), 'petra@example.com')
    await userEvent.type(screen.getByLabelText(/^Name of the child/), 'Eva')
    await userEvent.type(screen.getByLabelText(/^Date of birth/), '2021-05-05')
    await userEvent.selectOptions(screen.getByLabelText(/^Course or instrument/), 'instrument-2')
    await userEvent.click(screen.getByLabelText('Monday'))
    await userEvent.type(screen.getByLabelText(/already play/), 'recorder')
    await userEvent.click(screen.getByLabelText(/I have read the privacy notice/))
    await userEvent.click(screen.getByRole('button', { name: 'Send the application' }))

    await screen.findByText(/We have your application/)
    const [, init] = fetch.mock.calls.find(([, one]) => one?.method === 'POST')!
    expect(JSON.parse(String(init!.body))).toMatchObject({
      email: 'petra@example.com',
      language: 'en',
      instrument_id: 2,
      group_id: null,
      days: [0],
      plays: 'recorder',
      notice_seen: true,
    })
  })
})
