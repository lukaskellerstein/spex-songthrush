// Every signed-in screen is listed here, with the roles that see it.
import type { ReactNode } from 'react'
import type { Me, Role } from './api'
import type { Key } from './i18n'
import { Accounts } from './pages/Accounts'
import { Applications } from './pages/Applications'
import { Attendance } from './pages/Attendance'
import { Buildings } from './pages/Buildings'
import { Cancellations } from './pages/Cancellations'
import { ChildLessons } from './pages/ChildLessons'
import { Concerts } from './pages/Concerts'
import { Courses } from './pages/Courses'
import { Families } from './pages/Families'
import { FreeTimes } from './pages/FreeTimes'
import { Home } from './pages/Home'
import { Invoices } from './pages/Invoices'
import { MakeUps } from './pages/MakeUps'
import { MyConcerts } from './pages/MyConcerts'
import { MyConfirmations } from './pages/MyConfirmations'
import { MyFamily } from './pages/MyFamily'
import { MyHours } from './pages/MyHours'
import { MyInvoices } from './pages/MyInvoices'
import { MyMessages } from './pages/MyMessages'
import { MyOffers } from './pages/MyOffers'
import { MyTimetable } from './pages/MyTimetable'
import { NextTerm } from './pages/NextTerm'
import { Numbers } from './pages/Numbers'
import { Payments } from './pages/Payments'
import { Prices } from './pages/Prices'
import { Rentals } from './pages/Rentals'
import { SchoolYears } from './pages/SchoolYears'
import { TeacherRates } from './pages/TeacherRates'
import { Teachers } from './pages/Teachers'
import { TeachersPay } from './pages/TeachersPay'
import { Timetable } from './pages/Timetable'
import { WriteParents } from './pages/WriteParents'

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
  { path: '/numbers', label: 'nav.numbers', roles: ['office'], render: () => <Numbers /> },
  { path: '/timetable', label: 'nav.timetable', roles: ['office'], render: () => <Timetable /> },
  { path: '/cancellations', label: 'nav.cancellations', roles: ['office'], render: () => <Cancellations /> },
  { path: '/concerts', label: 'nav.concerts', roles: ['office'], render: () => <Concerts /> },
  { path: '/applications', label: 'nav.applications', roles: ['office'], render: () => <Applications /> },
  { path: '/next-term', label: 'nav.confirmation', roles: ['office'], render: () => <NextTerm /> },
  { path: '/invoices', label: 'nav.invoices', roles: ['office'], render: () => <Invoices /> },
  { path: '/payments', label: 'nav.payments', roles: ['office'], render: () => <Payments /> },
  { path: '/pay', label: 'nav.pay', roles: ['office'], render: () => <TeachersPay /> },
  { path: '/rentals', label: 'nav.rentals', roles: ['office'], render: () => <Rentals /> },
  { path: '/families', label: 'nav.families', roles: ['office'], render: () => <Families /> },
  { path: '/write', label: 'nav.write', roles: ['office'], render: () => <WriteParents /> },
  { path: '/teachers', label: 'nav.teachers', roles: ['office'], render: () => <Teachers /> },
  { path: '/buildings', label: 'nav.buildings', roles: ['office'], render: () => <Buildings /> },
  { path: '/years', label: 'nav.years', roles: ['office'], render: () => <SchoolYears /> },
  { path: '/courses', label: 'nav.courses', roles: ['office'], render: () => <Courses /> },
  { path: '/prices', label: 'nav.prices', roles: ['director'], render: () => <Prices /> },
  { path: '/rates', label: 'nav.rates', roles: ['director'], render: () => <TeacherRates /> },
  { path: '/my-timetable', label: 'nav.myTimetable', roles: ['teacher'], render: () => <MyTimetable /> },
  { path: '/attendance', label: 'nav.attendance', roles: ['teacher'], render: () => <Attendance /> },
  { path: '/lessons', label: 'nav.lessons', roles: ['parent'], render: () => <ChildLessons /> },
  { path: '/my-concerts', label: 'nav.concerts', roles: ['parent'], render: () => <MyConcerts /> },
  { path: '/make-ups', label: 'nav.makeups', roles: ['parent'], render: () => <MakeUps /> },
  { path: '/offers', label: 'nav.offers', roles: ['parent'], render: () => <MyOffers /> },
  { path: '/confirm', label: 'nav.confirmations', roles: ['parent'], render: () => <MyConfirmations /> },
  { path: '/free-times', label: 'nav.freeTimes', roles: ['teacher'], render: () => <FreeTimes /> },
  { path: '/my-hours', label: 'nav.myHours', roles: ['teacher'], render: () => <MyHours /> },
  { path: '/my-invoices', label: 'nav.myInvoices', roles: ['parent'], render: () => <MyInvoices /> },
  { path: '/family', label: 'nav.family', roles: ['parent'], render: () => <MyFamily /> },
  { path: '/messages', label: 'nav.messages', roles: ['parent'], render: () => <MyMessages /> },
]

// The director also sees all office screens.
export function canSee(role: Role, screen: Screen): boolean {
  return screen.roles.includes(role) || (role === 'director' && screen.roles.includes('office'))
}
