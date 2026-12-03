// Spec 015 Personal data.
import { MantineProvider } from '@mantine/core'
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../src/App'

afterEach(() => {
  cleanup()
  window.localStorage.clear()
  vi.unstubAllGlobals()
})

const family = {
  id: 1,
  email: 'novak@example.com',
  name: 'Jana',
  phone: '',
  language: 'en',
  left_on: null,
  students: [
    { id: 1, name: 'Anna', birth_date: '2020-01-01', photo: true },
    { id: 2, name: 'Ben', birth_date: '2021-01-01', photo: false },
  ],
}

function open(path: string, role: string, data: unknown) {
  window.localStorage.setItem('songthrush.language', 'en')
  vi.stubGlobal('fetch', async (url: string) =>
    Response.json(url === '/api/identity/me' ? { id: 'x', name: 'X', role } : data),
  )
  render(
    <MantineProvider>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </MantineProvider>,
  )
}

describe('A1 a parent downloads all data', () => {
  it('a1 has the download on the family page', async () => {
    open('/family', 'parent', family)
    const link = await screen.findByRole('link', { name: 'Download all our data' })
    expect(link.getAttribute('href')).toBe('/api/school/my/download')
  })
})

describe('A2 the office sees the photo answers', () => {
  it('a2 shows yes or no beside each child, in Czech', async () => {
    open('/families', 'office', [family])
    await screen.findByText('Anna (foto: ano), Ben (foto: ne)')
  })
})
