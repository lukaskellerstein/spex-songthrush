// Spec 004 Timetable.
import { MantineProvider } from '@mantine/core'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, it, vi } from 'vitest'
import { App } from '../src/App'

const CHILDREN = [
  {
    student_id: 1,
    name: 'Anna Smith',
    notes: [],
    lessons: [
      {
        id: 1,
        date: '2030-09-02',
        start: '15:00',
        end: '15:45',
        course: 'Housle',
        teacher: 'Klára Marek',
        building: 'Hlavní budova',
        room: 'Učebna 1',
        status: 'planned',
      },
    ],
  },
]

afterEach(() => {
  cleanup()
  window.localStorage.clear()
  vi.unstubAllGlobals()
})

describe('A6 a parent sees the lessons of their children', () => {
  it('a6 in the language of the parent', async () => {
    window.localStorage.setItem('songthrush.language', 'en')
    vi.stubGlobal(
      'fetch',
      vi.fn(async (path: string) =>
        Response.json(
          path === '/api/identity/me' ? { id: '1', name: 'Alex', role: 'parent' } : CHILDREN,
        ),
      ),
    )
    render(
      <MantineProvider>
        <MemoryRouter initialEntries={['/lessons']}>
          <App />
        </MemoryRouter>
      </MantineProvider>,
    )

    await screen.findByRole('heading', { name: 'Anna Smith' })
    screen.getByRole('heading', { name: 'Lessons' })
    screen.getByText(/Monday.*2 September 2030/)
    screen.getByText('15:00–15:45')

    await userEvent.click(screen.getByText('Česky'))
    screen.getByRole('heading', { name: 'Rozvrh' })
    screen.getByText(/pondělí.*2\. září 2030/)
  })
})
