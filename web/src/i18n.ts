export type Lang = "cs" | "en";

type Pair = [cs: string, en: string];

const pairs: Record<string, Pair> = {
  // refusals
  "error.age_outside": ["Věk ({age}) neodpovídá této skupině.", "The age ({age}) is outside this group's range."],
  "error.already_enrolled": ["Tento student už v této hodině je.", "This student already has this place."],
  "error.already_held": ["Lekce už je zapsána jako proběhlá.", "The lesson is already marked as held."],
  "error.already_paid": ["Faktura je už zaplacená.", "The invoice is already paid."],
  "error.already_refunded": ["Za tuto lekci už se vracejí peníze.", "Money is already being returned for this lesson."],
  "error.bad_dates": ["Zkontrolujte data.", "Please check the dates."],
  "error.bad_file": ["Soubor z banky nelze přečíst (řádek {line}). Nic se nenačetlo.", "The bank file cannot be read (line {line}). Nothing was loaded."],
  "error.bad_times": ["Zkontrolujte časy.", "Please check the times."],
  "error.building_closed": ["Budova je v tu dobu zavřená.", "The building is closed at that time."],
  "error.cannot_excuse": ["Tuto lekci už nelze omluvit.", "This lesson can no longer be excused."],
  "error.cannot_move": ["Tuto lekci nelze přesunout.", "This lesson cannot be moved."],
  "error.concert_booked": ["V tu dobu je koncert ({date}).", "A concert is booked then ({date})."],
  "error.conflict": ["Mezitím se něco změnilo, zkuste to znovu.", "Something changed meanwhile, please try again."],
  "error.day_off": ["Ten den se neučí.", "There are no lessons that day."],
  "error.deposit_not_due": ["Zálohu zatím nelze vrátit (nástroj nevrácen v pořádku, nebo záloha nezaplacena).", "The deposit cannot be returned yet."],
  "error.director_exists": ["Účet ředitele už existuje.", "A director account already exists."],
  "error.email_taken": ["Tento e-mail už má účet.", "This email already has an account."],
  "error.free_time_overlap": ["Překrývá se s jiným volným termínem.", "It overlaps another free time."],
  "error.group_full": ["Skupina je plná.", "The group is full."],
  "error.in_past": ["Ten čas už uplynul.", "That time has passed."],
  "error.instrument_unavailable": ["Nástroj je půjčený nebo v opravě.", "The instrument is rented or in repair."],
  "error.invalid": ["Zkontrolujte vyplněné údaje: {fields}", "Please check these fields: {fields}"],
  "error.lesson_cancelled": ["Lekce je zrušená.", "The lesson is cancelled."],
  "error.link_invalid": ["Odkaz už neplatí. Nechte si poslat nový.", "The link is no longer valid. Please ask for a new one."],
  "error.month_closed": ["Měsíc je uzavřený.", "The month is closed."],
  "error.month_not_over": ["Měsíc ještě neskončil.", "The month is not over yet."],
  "error.month_open": ["Nejdřív měsíc uzavřete.", "Close the month first."],
  "error.month_unmarked": ["Neoznačených lekcí: {count}. Měsíc zatím nelze uzavřít.", "Unmarked lessons: {count}. The month cannot be closed yet."],
  "error.no_lessons_left": ["V tomto pololetí už žádné lekce nezbývají.", "No lessons are left in this term."],
  "error.no_make_up": ["Na náhradní lekci tu není nárok.", "There is no right to a make-up lesson here."],
  "error.no_such_invoice": ["Faktura s tímto číslem neexistuje.", "There is no invoice with this number."],
  "error.no_teacher": ["Učitel není k dispozici.", "The teacher is not available."],
  "error.not_a_student": ["Tento student nemá žádný kurz.", "This student has no course."],
  "error.not_allowed": ["Na toto nemáte oprávnění.", "You are not allowed to do this."],
  "error.not_czk": ["Platba není v CZK.", "The payment is not in CZK."],
  "error.not_found": ["Nenalezeno.", "Not found."],
  "error.not_signed_in": ["Přihlaste se prosím.", "Please sign in."],
  "error.not_yet": ["Lekce ještě nezačala.", "The lesson has not started yet."],
  "error.number_taken": ["Toto číslo už existuje.", "This number already exists."],
  "error.outside_term": ["Datum je mimo pololetí.", "The date is outside the term."],
  "error.password_short": ["Heslo musí mít aspoň {min} znaků.", "The password needs at least {min} characters."],
  "error.price_missing": ["Chybí cena: {code}. Doplní ji ředitel.", "A price is missing: {code}."],
  "error.rate_missing": ["Chybí sazba učitele: {teachers}", "A pay rate is missing: {teachers}"],
  "error.room_busy": ["Učebna je obsazená ({date}).", "The room is taken ({date})."],
  "error.room_unsuitable": ["Učebna se pro tento kurz nehodí.", "The room is not suitable for this course."],
  "error.student_busy": ["Student má v tu dobu jinou lekci ({date}).", "The student has another lesson then ({date})."],
  "error.teacher_busy": ["Učitel má v tu dobu jinou lekci ({date}).", "The teacher has another lesson then ({date})."],
  "error.teacher_unavailable": ["Učitel v tu dobu v této budově neučí.", "The teacher does not teach there at that time."],
  "error.time_not_offered": ["Tento termín nelze pro tuto lekci použít.", "This time cannot be used for this lesson."],
  "error.time_taken": ["Termín už si někdo vzal.", "Someone else has taken this time."],
  "error.too_late": ["Na to už je pozdě.", "It is too late for this."],
  "error.too_many_applications": ["Příliš mnoho otevřených přihlášek. Zavolejte nám.", "Too many open applications. Please call us."],
  "error.too_many_attempts": ["Příliš mnoho pokusů. Zkuste to za 15 minut.", "Too many attempts. Try again in 15 minutes."],
  "error.travel_time": ["Učitel potřebuje 30 minut na přesun mezi budovami ({date}).", "The teacher needs 30 minutes between buildings ({date})."],
  "error.unpaid_block": ["Náhradní lekce lze rezervovat až po zaplacení faktury.", "Make-up lessons can be booked once the invoice is paid."],
  "error.unpaid_next_term": ["Faktura je více než 30 dní po splatnosti. Místo na další pololetí lze nabídnout a potvrdit až po zaplacení.", "An invoice is more than 30 days overdue. A place for next term can be offered and confirmed once it is paid."],
  "error.wrong_password": ["Nesprávný e-mail nebo heslo.", "Wrong email or password."],
  "error.wrong_status": ["To už v tomto stavu nelze.", "This is no longer possible."],
  "error.unknown": ["Něco se nepovedlo. Zkuste to znovu.", "Something went wrong. Please try again."],

  // public and parent pages
  apply: ["Přihláška", "Apply"],
  signIn: ["Přihlásit se", "Sign in"],
  signOut: ["Odhlásit se", "Sign out"],
  parentSignIn: ["Rodiče: pošleme vám odkaz e-mailem", "Parents: we email you a link"],
  staffSignIn: ["Učitelé a kancelář", "Teachers and office"],
  sendLink: ["Poslat odkaz", "Send the link"],
  linkSent: ["Pokud tento e-mail známe, odkaz je na cestě.", "If we know this email, the link is on its way."],
  email: ["E-mail", "Email"],
  password: ["Heslo", "Password"],
  parentName: ["Vaše jméno (příjmení a jméno)", "Your name"],
  phone: ["Telefon", "Phone"],
  language: ["Jazyk", "Language"],
  childName: ["Jméno studenta", "Student's name"],
  birthDate: ["Datum narození", "Date of birth"],
  course: ["Kurz nebo nástroj", "Course or instrument"],
  length: ["Délka lekce (min)", "Lesson length (min)"],
  preferred: ["Které dny a časy vám vyhovují?", "Which days and times suit you?"],
  experience: ["Na co už dítě hraje?", "What does the student already play?"],
  send: ["Odeslat", "Send"],
  received: ["Děkujeme, přihlášku jsme dostali. Ozveme se.", "Thank you, we have your application. We will be in touch."],
  home: ["Přehled", "Overview"],
  makeups: ["Náhradní lekce", "Make-up lessons"],
  invoices: ["Faktury", "Invoices"],
  addChild: ["Přihlásit dalšího", "Add a student"],
  settings: ["Nastavení", "Settings"],
  offers: ["Nabídnutá místa", "Places offered to you"],
  accept: ["Přijmout", "Accept"],
  decline: ["Odmítnout", "Decline"],
  reenrol: ["Pokračujete v dalším pololetí?", "Do you continue next term?"],
  confirmBy: ["Potvrďte do", "Please confirm by"],
  continue: ["Pokračujeme", "We continue"],
  stop: ["Nepokračujeme", "We stop"],
  applications: ["Přihlášky", "Applications"],
  "status.new": ["přijata", "received"],
  "status.trial": ["zkušební lekce", "trial lesson"],
  "status.waiting": ["na čekací listině", "on the waiting list"],
  "status.offered": ["místo nabídnuto", "place offered"],
  places: ["Pravidelné lekce", "Weekly lessons"],
  upcoming: ["Nejbližší lekce", "Next lessons"],
  past: ["Proběhlé lekce a poznámky", "Past lessons and notes"],
  excuse: ["Omluvit", "Excuse"],
  excuseAsk: ["Omluvit tuto lekci? Alespoň 24 hodin předem se počítá jako omluvená, později jako neomluvená.", "Excuse this lesson? At least 24 hours ahead it counts as excused, later as not excused."],
  "mark.attended": ["přítomen", "attended"],
  "mark.excused": ["omluveno", "excused"],
  "mark.not_excused": ["neomluveno", "not excused"],
  "mark.teacher_cancelled": ["zrušil učitel", "cancelled by the teacher"],
  cancelled: ["zrušeno", "cancelled"],
  trial: ["zkušební lekce", "trial lesson"],
  makeup: ["náhradní lekce", "make-up lesson"],
  concerts: ["Koncerty", "Concerts"],
  noMakeups: ["Teď nemáte nárok na žádnou náhradní lekci.", "You have no make-up lesson to book right now."],
  missed: ["Zameškaná lekce", "Missed lesson"],
  "why.owed": ["zrušena školou nebo učitelem", "cancelled by the school or teacher"],
  "why.excused": ["omluvená (jedna náhrada za pololetí a kurz)", "excused (one make-up per course and term)"],
  noTimes: ["Učitel zatím nenabídl žádný volný termín.", "The teacher has not offered a free time yet."],
  book: ["Rezervovat", "Book"],
  number: ["Číslo", "Number"],
  term: ["Pololetí", "Term"],
  issued: ["Vystaveno", "Issued"],
  due: ["Splatnost", "Due"],
  total: ["Celkem", "Total"],
  paid: ["Zaplaceno", "Paid"],
  unpaid: ["Nezaplaceno", "Not paid"],
  remaining: ["Zbývá zaplatit", "Still to pay"],
  account: ["Číslo účtu", "Bank account"],
  vs: ["Variabilní symbol", "Variable symbol"],
  payCard: ["Zaplatit kartou", "Pay by card"],
  print: ["Vytisknout", "Print"],
  fakeCard: ["Zkušební platba kartou (žádné peníze se neposílají)", "Test card payment (no money moves)"],
  payNow: ["Zaplatit", "Pay"],
  declineCard: ["Zamítnout platbu", "Decline the payment"],
  photoConsent: ["Souhlasím s fotografováním na koncertech", "I agree to photos at concerts"],
  messages: ["Které zprávy chcete dostávat", "Which messages you want"],
  alwaysSent: ["Faktury a upomínky posíláme vždy.", "Invoices and reminders are always sent."],
  "pref.place_offered": ["Nabídka a potvrzení místa (e-mail)", "Offering and keeping a place (email)"],
  "pref.lesson_cancelled": ["Zrušená lekce (e-mail)", "A lesson is cancelled (email)"],
  "pref.sms_cancelled": ["Zrušená lekce v týž den (SMS)", "Cancelled the same day (text message)"],
  "pref.makeup_booked": ["Rezervace náhradní lekce (e-mail)", "A make-up lesson is booked (email)"],
  "pref.school_news": ["Zprávy od školy (e-mail)", "News from the school (email)"],
  myData: ["Moje údaje", "My data"],
  download: ["Stáhnout všechny údaje o rodině", "Download all data about the family"],
  save: ["Uložit", "Save"],
  saved: ["Uloženo.", "Saved."],
  sure: ["Opravdu?", "Are you sure?"],
  loading: ["Načítám…", "Loading…"],
  nothing: ["Nic tu není.", "Nothing here."],
};

const pick = (i: 0 | 1) => Object.fromEntries(Object.entries(pairs).map(([k, v]) => [k, v[i]]));
export const texts: Record<Lang, Record<string, string>> = { cs: pick(0), en: pick(1) };

export const t = (lang: Lang, key: string): string => texts[lang][key] ?? key;

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const WEEKDAYS: Record<Lang, string[]> = {
  cs: ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"],
  en: ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
};

export function date(iso: string | null | undefined, lang: Lang = "cs"): string {
  if (!iso) return "";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return lang === "cs" ? `${d}. ${m}. ${y}` : `${d} ${MONTHS[m - 1]} ${y}`;
}

export const weekdayOf = (iso: string, lang: Lang) => WEEKDAYS[lang][(new Date(iso + "T12:00:00").getDay() + 6) % 7];
export const time = (v: string) => v.slice(0, 5);
export const money = (v: number) => `${v.toLocaleString("cs-CZ")} Kč`;

export function errorText(lang: Lang, code: string, params: Record<string, unknown> = {}): string {
  const template = texts[lang][`error.${code}`] ?? texts[lang]["error.unknown"];
  return template.replace(/\{(\w+)\}/g, (_, name) => {
    const value = String(params[name] ?? "");
    return /^\d{4}-\d{2}-\d{2}$/.test(value) ? date(value, lang) : value;
  });
}
