export type Role = 'parent' | 'teacher' | 'office' | 'director'

export interface Me {
  id: string
  role: Role
  name: string
  family_id: string | null
  language: 'cs' | 'en'
}

export interface Course {
  instrument: string | null
  group: { cs: string; en: string } | null
  group_course_id?: string | null
  duration?: number | null
}

export interface Term {
  id: string
  school_year: string
  number: number
  start: string
  end: string
}

export interface Break {
  id: string
  school_year: string
  name: string
  start: string
  end: string
}

export interface Place {
  room: string
  building: string
}

export interface Student {
  child_id: string
  name: string
  mark: Mark | null
  note: string
  excused: boolean
  excused_in_time: boolean | null
  trial: boolean
  parent?: string
  phone?: string
  email?: string
}

export type Mark = 'attended' | 'excused' | 'not_excused'

export interface Lesson extends Place {
  id: string
  date: string
  start: string
  duration: number
  kind: 'regular' | 'makeup' | 'moved' | 'trial'
  course: Course
  teacher_id: string
  teacher_name: string
  room_id: string
  cancelled_by: 'teacher' | 'school' | null
  cancel_reason: string
  marked: boolean
  students: Student[]
}

export interface Slot extends Place {
  id: string
  term_id: string
  weekday: number
  start: string
  duration: number
  course: Course
  teacher_id: string
  teacher_name: string
  room_id: string
  start_date: string
  end_date: string | null
}

export interface TimetableSlot extends Slot {
  students: { enrolment_id: string; child_id: string; name: string; from: string; to: string | null }[]
  capacity: number
  taken: number | null
}

export interface Building {
  id: string
  name: string
  hours: Record<string, [string, string]>
}

export interface Room {
  id: string
  name: string
  building_id: string
  building: string
  capacity: number
  has_piano: boolean
  grand_piano: boolean
  drum_room: boolean
  is_hall: boolean
}

export interface Places {
  buildings: Building[]
  rooms: Room[]
}

export interface Availability {
  building_id: string
  weekday: number
  start: string
  end: string
}

export interface Teacher {
  id: string
  name: string
  email: string
  phone: string
  teaches: string[]
  active: boolean
  availability: Availability[]
}

export interface GroupCourse {
  id: string
  name_cs: string
  name_en: string
  kind: string
  duration: number
  capacity: number
  age_min: number
  age_max: number
  active: boolean
}

export interface PublicCourses {
  instruments: string[]
  durations: number[]
  groups: Omit<GroupCourse, 'capacity' | 'active'>[]
}

export interface Child {
  id: string
  name: string
  birth_date: string
  photo_consent: boolean | null
}

export interface Portal {
  family: {
    id: string
    name: string
    email: string
    phone: string
    language: 'cs' | 'en'
    address: string
    makeup_blocked: boolean
  }
  children: Child[]
  /** `id` is the id of the weekly time, not of the enrolment (see the backend's slot_view). */
  enrolments: (Slot & { child_id: string; term: Term; from: string })[]
  lessons: Lesson[]
  applications: { id: string; child: string; status: string; course: Course }[]
  offers: (Place & {
    id: string
    child: string
    course: Course
    teacher_name: string
    weekday: number
    start: string
    start_date: string
  })[]
  continuations: {
    id: string
    child: string
    deadline: string
    term: Term
    course: Course
    teacher_name: string
    weekday: number
    start: string
    open: boolean
  }[]
  makeup_rights: {
    lesson_id: string
    child_id: string
    child: string
    reason: 'cancelled' | 'excused'
    date: string
    course: Course
    teacher_name: string
  }[]
  concerts: (Place & {
    title: string
    date: string
    start: string
    pieces: { child: string; piece: string; teacher: string }[]
  })[]
}

export interface InvoiceLine {
  kind: 'course' | 'discount' | 'rent' | 'deposit' | 'refund'
  amount: number
  details: {
    child: string
    course?: Course
    lessons?: number
    lessons_total?: number
    number?: string
    instrument?: string
    date?: string
    percent?: number // discount lines; missing on invoices from before 15 %
  }
}

export interface Invoice {
  id: string
  number: string
  variable_symbol: string
  family_id: string
  family_name: string
  term: string
  issued_on: string
  due_on: string
  total: number
  status: 'issued' | 'paid' | 'cancelled'
  paid_on: string | null
  remaining: number
  overdue: boolean
}

export interface InvoiceDetail extends Invoice {
  address: string
  issuer: { name: string; address: string; company_id: string; bank_account: string }
  cancel_reason: string
  lines: InvoiceLine[]
}

export interface Rental {
  id: string
  instrument_id: string
  number: string
  kind: string
  size: string
  family_id: string
  child_id: string
  child: string
  rented_on: string
  returned_on: string | null
  return_condition: '' | 'good' | 'damaged'
  return_note: string
  deposit_returned_on: string | null
  deposit_paid: boolean
}

export interface FamilyRow {
  id: string
  name: string
  email: string
  phone: string
  language: 'cs' | 'en'
  address: string
  left_on: string | null
  makeup_blocked: boolean
  children: Child[]
}

export interface Application {
  id: string
  status: string
  parent_name: string
  email: string
  phone: string
  language: 'cs' | 'en'
  child: string
  child_id: string | null
  birth_date: string
  course: Course
  preferred_times: string
  experience: string
  sent: string
  family_id: string | null
  offer: (Place & { id: string; weekday: number; start: string; teacher_name: string }) | null
}

export interface Account {
  id: string
  email: string
  name: string
  role: 'office' | 'teacher'
  active: boolean
}

export interface Message {
  id: string
  channel: 'email' | 'sms'
  category: string
  to: string
  subject: string
  body: string
  at: string
}

export interface SummerCourse extends Place {
  id: string
  first_day: string
  last_day: string
  start: string
  end: string
  price: number | null
  places: number
  minimum: number
  decided_on: string
  confirmed: boolean
  cancelled: boolean
  cancel_reason: string
}

export interface SummerBooking {
  id: string
  family_id: string
  child_id: string
  child: string
  amount: number
  status: 'paying' | 'booked' | 'declined' | 'refund_due' | 'refunded'
}
