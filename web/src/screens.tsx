// Every signed-in screen is listed here, with the roles that see it.
import type { ReactNode } from 'react'
import type { Me, Role } from './api'
import type { Key } from './i18n'
import { Accounts } from './pages/Accounts'
import { Home } from './pages/Home'

export interface Screen {
  path: string
  label: Key
  roles: Role[]
  render: (me: Me) => ReactNode
}

export const SCREENS: Screen[] = [
  {
    path: '/',
    label: 'nav.home',
    roles: ['director', 'office', 'teacher', 'parent'],
    render: (me) => <Home me={me} />,
  },
  {
    path: '/accounts/office',
    label: 'nav.officeAccounts',
    roles: ['director'],
    render: () => <Accounts key="office" role="office" title="nav.officeAccounts" />,
  },
  {
    path: '/accounts/teachers',
    label: 'nav.teacherAccounts',
    roles: ['office'],
    render: () => <Accounts key="teacher" role="teacher" title="nav.teacherAccounts" />,
  },
]

// The director also sees all office screens.
export function canSee(role: Role, screen: Screen): boolean {
  return screen.roles.includes(role) || (role === 'director' && screen.roles.includes('office'))
}
