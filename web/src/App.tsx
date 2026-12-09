import type { ReactNode } from 'react'
import { Link, Navigate, Outlet, Route, Routes } from 'react-router-dom'
import { PublicShell, Shell, type NavGroup } from './components/layout'
import { homeOf, useAuth } from './lib/auth'
import { CzechOnly, useLang } from './lib/i18n'
import type { Role } from './lib/types'
import { PricesAdmin, Rates } from './pages/director/Director'
import { Accounts } from './pages/office/Accounts'
import { Applications, WaitingList } from './pages/office/Applications'
import { Concerts } from './pages/office/Concerts'
import { Families, FamilyDetail } from './pages/office/Families'
import { Instruments } from './pages/office/Instruments'
import { Lessons } from './pages/office/Lessons'
import { Messages } from './pages/office/Messages'
import { BankStatement, InvoicePage, Invoices, Invoicing, Payments, Refunds, UnpaidPage } from './pages/office/Money'
import { Overview } from './pages/office/Overview'
import { TeacherPay } from './pages/office/Pay'
import { Courses, PlacesPage, SchoolYear, Teachers } from './pages/office/School'
import { Stats } from './pages/office/Stats'
import { SummerCourses } from './pages/office/SummerCourses'
import { Timetable } from './pages/office/Timetable'
import { ParentConcerts } from './pages/parent/Concerts'
import { ParentHome } from './pages/parent/Home'
import { ParentInvoice, ParentInvoices } from './pages/parent/Invoices'
import { ParentLayout } from './pages/parent/Layout'
import { ParentLessons } from './pages/parent/Lessons'
import { ParentMakeUp } from './pages/parent/MakeUp'
import { ParentOffers } from './pages/parent/Offers'
import { ParentSettings } from './pages/parent/Settings'
import { ParentSummerCourse } from './pages/parent/SummerCourse'
import { TestCardPage } from './pages/parent/TestCard'
import { PasswordPage } from './pages/Password'
import { ApplyPage } from './pages/public/Apply'
import { PriceList, PricesPage } from './pages/public/Prices'
import { SignInPage, StaffSignInPage, VerifyPage } from './pages/public/SignIn'
import { TeacherAvailability, TeacherFreeTimes, TeacherStudents, TeacherUnmarked, TeacherWeek } from './pages/teacher/Teacher'

/** Lets in only the given roles; others go to sign in or to their own start page. */
function Only({ roles, signIn, children }: { roles: Role[]; signIn: string; children: ReactNode }) {
  const { me } = useAuth()
  if (!me) return <Navigate to={signIn} replace />
  if (!roles.includes(me.role)) return <Navigate to={homeOf(me.role)} replace />
  return <>{children}</>
}

const teacherNav: NavGroup[] = [
  {
    links: [
      ['/teacher', 'Dnes a týden'],
      ['/teacher/unmarked', 'Nezapsané lekce'],
      ['/teacher/students', 'Moji žáci'],
      ['/teacher/free-times', 'Termíny náhrad'],
      ['/teacher/availability', 'Kdy mohu učit'],
      ['/teacher/password', 'Změna hesla'],
    ],
  },
]

function officeNav(role: Role): NavGroup[] {
  const director = role === 'director'
  return [
    { links: [['/office', 'Přehled']] },
    {
      title: 'Žáci',
      links: [
        ['/office/applications', 'Přihlášky'],
        ['/office/waiting-list', 'Čekací listina'],
        ['/office/families', 'Rodiny'],
        ['/office/messages', 'Zprávy'],
      ],
    },
    {
      title: 'Výuka',
      links: [
        ['/office/timetable', 'Rozvrh'],
        ['/office/lessons', 'Lekce a nemoci'],
        ['/office/teachers', 'Učitelé'],
        ['/office/school-year', 'Školní rok'],
        ['/office/places', 'Budovy a učebny'],
        ['/office/courses', 'Skupinové kurzy'],
        ['/office/concerts', 'Koncerty'],
        ['/office/summer-courses', 'Letní kurz'],
      ],
    },
    {
      title: 'Peníze',
      links: [
        ['/office/invoicing', 'Vystavení faktur'],
        ['/office/invoices', 'Faktury'],
        ['/office/bank', 'Bankovní výpis'],
        ['/office/payments', 'Platby k vyřízení'],
        ['/office/unpaid', 'Nezaplacené'],
        ['/office/refunds', 'Peníze k vrácení'],
        ['/office/instruments', 'Nástroje'],
        ['/office/pay', 'Odměny učitelů'],
      ],
    },
    {
      title: 'Správa',
      links: [
        ['/office/stats', 'Čísla o škole'],
        ...(director
          ? ([
              ['/office/prices', 'Ceny'],
              ['/office/rates', 'Sazby učitelů'],
              ['/office/accounts', 'Účty kanceláře'],
            ] as [string, string][])
          : ([['/office/teacher-accounts', 'Účty učitelů']] as [string, string][])),
        ['/office/password', 'Změna hesla'],
      ],
    },
  ]
}

function StaffLayout({ nav }: { nav: NavGroup[] }) {
  return (
    <CzechOnly>
      <Shell nav={nav}>
        <Outlet />
      </Shell>
    </CzechOnly>
  )
}

function NotFound() {
  const { t } = useLang()
  return (
    <PublicShell>
      <h1>{t('Stránka nenalezena', 'Page not found')}</h1>
      <Link to="/">{t('Na úvod', 'Go to the start')}</Link>
    </PublicShell>
  )
}

export function App() {
  const { me, failed, retry } = useAuth()
  const { t } = useLang()

  if (failed) {
    return (
      <div className="public">
        <main>
          <p role="alert">{t('Systém je chvíli nedostupný.', 'The system is unavailable at the moment.')}</p>
          <button type="button" onClick={retry}>
            {t('Zkusit znovu', 'Try again')}
          </button>
        </main>
      </div>
    )
  }
  if (me === undefined) return <p className="muted">{t('Načítám…', 'Loading…')}</p>

  const office = officeNav(me?.role ?? 'office')
  const staff = '/staff'
  const director = (page: ReactNode) => (
    <Only roles={['director']} signIn={staff}>
      {page}
    </Only>
  )

  return (
    <Routes>
      <Route path="/" element={<Navigate to={me ? homeOf(me.role) : '/signin'} replace />} />
      <Route path="/signin" element={<SignInPage />} />
      <Route path="/signin/verify" element={<VerifyPage />} />
      <Route
        path="/staff"
        element={
          <CzechOnly>
            <StaffSignInPage />
          </CzechOnly>
        }
      />
      <Route path="/apply" element={<ApplyPage />} />
      <Route path="/prices" element={<PricesPage />} />
      <Route path="/pay/test/:sessionId" element={<TestCardPage />} />

      <Route
        path="/portal"
        element={
          <Only roles={['parent']} signIn="/signin">
            <ParentLayout />
          </Only>
        }
      >
        <Route index element={<ParentHome />} />
        <Route path="lessons" element={<ParentLessons />} />
        <Route path="makeup" element={<ParentMakeUp />} />
        <Route path="offers" element={<ParentOffers />} />
        <Route path="invoices" element={<ParentInvoices />} />
        <Route path="invoices/:id" element={<ParentInvoice />} />
        <Route path="concerts" element={<ParentConcerts />} />
        <Route path="summer-course" element={<ParentSummerCourse />} />
        <Route path="prices" element={<PriceList />} />
        <Route path="settings" element={<ParentSettings />} />
      </Route>

      <Route
        path="/teacher"
        element={
          <Only roles={['teacher']} signIn={staff}>
            <StaffLayout nav={teacherNav} />
          </Only>
        }
      >
        <Route index element={<TeacherWeek />} />
        <Route path="unmarked" element={<TeacherUnmarked />} />
        <Route path="students" element={<TeacherStudents />} />
        <Route path="free-times" element={<TeacherFreeTimes />} />
        <Route path="availability" element={<TeacherAvailability />} />
        <Route path="password" element={<PasswordPage />} />
      </Route>

      <Route
        path="/office"
        element={
          <Only roles={['office', 'director']} signIn={staff}>
            <StaffLayout nav={office} />
          </Only>
        }
      >
        <Route index element={<Overview />} />
        <Route path="applications" element={<Applications />} />
        <Route path="waiting-list" element={<WaitingList />} />
        <Route path="families" element={<Families />} />
        <Route path="families/:id" element={<FamilyDetail />} />
        <Route path="messages" element={<Messages />} />
        <Route path="timetable" element={<Timetable />} />
        <Route path="lessons" element={<Lessons />} />
        <Route path="teachers" element={<Teachers />} />
        <Route path="school-year" element={<SchoolYear />} />
        <Route path="places" element={<PlacesPage />} />
        <Route path="courses" element={<Courses />} />
        <Route path="concerts" element={<Concerts />} />
        <Route path="summer-courses" element={<SummerCourses />} />
        <Route path="invoicing" element={<Invoicing />} />
        <Route path="invoices" element={<Invoices />} />
        <Route path="invoices/:id" element={<InvoicePage />} />
        <Route path="bank" element={<BankStatement />} />
        <Route path="payments" element={<Payments />} />
        <Route path="unpaid" element={<UnpaidPage />} />
        <Route path="refunds" element={<Refunds />} />
        <Route path="instruments" element={<Instruments />} />
        <Route path="pay" element={<TeacherPay />} />
        <Route path="stats" element={<Stats />} />
        <Route
          path="teacher-accounts"
          element={
            <Only roles={['office']} signIn={staff}>
              <Accounts key="teacher" role="teacher" />
            </Only>
          }
        />
        <Route path="accounts" element={director(<Accounts key="office" role="office" />)} />
        <Route path="prices" element={director(<PricesAdmin />)} />
        <Route path="rates" element={director(<Rates />)} />
        <Route path="password" element={<PasswordPage />} />
      </Route>

      <Route path="*" element={<NotFound />} />
    </Routes>
  )
}
