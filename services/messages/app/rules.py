"""Choices, expiry, recipients and the texts of the messages, as pure functions.

Parents get cs or en (PRD A22). Values that come from events were typed by someone, so each
is put on one line.
"""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime

from songthrush_common.clock import PRAGUE

# --- choices, expiry, recipients ----------------------------------------------------------

SIGNIN_LINK = "signin_link"

# What a parent may switch off (PRD A21). Everything else always goes.
CHOICES: dict[str, tuple[str, ...]] = {
    "email": (
        "place_offer",
        "lesson_cancellation",
        "makeup_booking",
        "announcement",
        "trial_invitation",
        "lesson_moved",
    ),
    "sms": ("lesson_cancellation",),
}


def wanted(channel: str, kind: str, switched_off: set[tuple[str, str]]) -> bool:
    """Whether a message goes. Only what is listed in `CHOICES` can be switched off."""
    return kind not in CHOICES.get(channel, ()) or (channel, kind) not in switched_off


def choices(switched_off: set[tuple[str, str]]) -> dict[str, dict[str, bool]]:
    """Every switch of a family; on unless switched off."""
    return {
        channel: {category: (channel, category) not in switched_off for category in categories}
        for channel, categories in CHOICES.items()
    }


def switched_off_in(chosen: Mapping[str, Mapping[str, bool]]) -> set[tuple[str, str]]:
    return {
        (channel, category)
        for channel, categories in CHOICES.items()
        for category in categories
        if not chosen[channel][category]
    }


def expired(expires_at: datetime | None, now: datetime) -> bool:
    return expires_at is not None and now >= expires_at


@dataclass(frozen=True)
class Enrolled:
    family_id: uuid.UUID
    teacher_id: uuid.UUID
    course_id: uuid.UUID
    term_end: date
    status: str
    instrument: str | None = None


def current_enrolments(
    enrolments: Iterable[Enrolled], family_statuses: Mapping[uuid.UUID, str], today: date
) -> list[Enrolled]:
    """Active, in a term not ended, of a known family that has not left."""
    return [
        e
        for e in enrolments
        if e.status == "active"
        and e.term_end >= today
        and family_statuses.get(e.family_id) not in (None, "left")
    ]


def targeted(
    current: Iterable[Enrolled],
    to: str,
    target_id: uuid.UUID | None,
    instrument: str | None = None,
) -> list[uuid.UUID]:
    """The families a bulk email is aimed at, each once, whatever the number of children.

    `to` is "school", "teacher", "course" or "instrument"; `current` comes from
    `current_enrolments`.
    """
    return sorted(
        {
            e.family_id
            for e in current
            if to == "school"
            or (to == "teacher" and e.teacher_id == target_id)
            or (to == "course" and e.course_id == target_id)
            or (to == "instrument" and instrument and e.instrument == instrument)
        }
    )


# --- formats ------------------------------------------------------------------------------

_WEEKDAYS = {
    "cs": ("pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}


def language_of(language: str) -> str:
    """An unknown language gets Czech."""
    return language if language in _WEEKDAYS else "cs"


def _line(value: str) -> str:
    """Typed text on one line, so it cannot add lines of its own to a message."""
    return " ".join(str(value).split())


def money(amount: int | str, language: str) -> str:
    """"7 800 Kč" / "7,800 CZK" from whole crowns or an exact amount such as "7699.50"."""
    whole, _, cents = str(amount).partition(".")
    sign = "−" if whole.startswith("-") else ""
    grouped = f"{abs(int(whole)):,}"
    czech = language_of(language) == "cs"
    if czech:
        grouped = grouped.replace(",", " ")
    fraction = f"{',' if czech else '.'}{cents}" if cents.strip("0") else ""
    return f"{sign}{grouped}{fraction} {'Kč' if czech else 'CZK'}"


def day_text(day: date) -> str:
    return f"{day.day}. {day.month}. {day.year}"


def _moment(moment: datetime, language: str) -> tuple[str, str, str]:
    """Weekday, date and time on the school's wall clock."""
    local = moment.astimezone(PRAGUE)
    return _WEEKDAYS[language][local.weekday()], day_text(local), f"{local:%H:%M}"


def _when(moment: datetime, language: str) -> str:
    weekday, day, time = _moment(moment, language)
    return f"{weekday} {day} {'v' if language == 'cs' else 'at'} {time}"


def _letter(language: str, name: str, *paragraphs: str) -> str:
    """Greeting, the non-empty paragraphs and the signature."""
    greeting = "Dobrý den" if language == "cs" else "Hello"
    parts = [f"{greeting}, {name}," if language == "cs" else f"{greeting} {name},"]
    parts += [paragraph for paragraph in paragraphs if paragraph]
    return "\n\n".join([*parts, "Songthrush"]) + "\n"


# --- texts --------------------------------------------------------------------------------

_SIGNIN_LINK = {
    "cs": (
        "Přihlášení do Songthrush",
        "Dobrý den, {name},\n\n"
        "pro přihlášení do Songthrush otevřete tento odkaz:\n\n"
        "{url}\n\n"
        "Odkaz lze použít jen jednou a platí do {time} ({date}).\n"
        "Pokud jste o přihlášení nežádali, tento e-mail prosím ignorujte.\n\n"
        "Songthrush\n",
    ),
    "en": (
        "Sign in to Songthrush",
        "Hello {name},\n\n"
        "open this link to sign in to Songthrush:\n\n"
        "{url}\n\n"
        "The link works once and is valid until {time} ({date}).\n"
        "If you did not ask to sign in, please ignore this email.\n\n"
        "Songthrush\n",
    ),
}


def signin_link_email(language: str, name: str, url: str, expires_at: datetime) -> tuple[str, str]:
    """Subject and body."""
    language = language_of(language)
    subject, body = _SIGNIN_LINK[language]
    _, day, time = _moment(expires_at, language)
    return subject, body.format(name=_line(name), url=url, time=time, date=day)


_TRIAL = {
    "cs": (
        "Pozvánka na zkušební lekci",
        "Dobrý den, {name},\n\n"
        "zveme na zkušební lekci zdarma.\n\n"
        "Žák: {student}\n"
        "Kurz: {course}\n"
        "Termín: {day} {date} v {time} ({minutes} minut)\n"
        "Učitel: {teacher}\n"
        "Místo: {building}, učebna {room}\n\n"
        "Pozvánku najdete také v rodinném účtu:\n\n"
        "{url}\n\n"
        "Songthrush\n",
    ),
    "en": (
        "Invitation to a trial lesson",
        "Hello {name},\n\n"
        "we invite you to a free trial lesson.\n\n"
        "Student: {student}\n"
        "Course: {course}\n"
        "When: {day} {date} at {time} ({minutes} minutes)\n"
        "Teacher: {teacher}\n"
        "Where: {building}, room {room}\n\n"
        "You can also see the invitation in your family account:\n\n"
        "{url}\n\n"
        "Songthrush\n",
    ),
}


def trial_email(
    language: str,
    name: str,
    *,
    student_name: str,
    course_name: str,
    teacher_name: str,
    starts_at: datetime,
    minutes: int,
    room: str,
    building: str,
    url: str,
) -> tuple[str, str]:
    language = language_of(language)
    subject, body = _TRIAL[language]
    weekday, day, time = _moment(starts_at, language)
    return subject, body.format(
        name=_line(name),
        student=_line(student_name),
        course=_line(course_name),
        teacher=_line(teacher_name),
        day=weekday,
        date=day,
        time=time,
        minutes=minutes,
        room=_line(room),
        building=_line(building),
        url=url,
    )


def place_offer_email(
    language: str,
    name: str,
    *,
    student_name: str,
    course_name: str,
    teacher_name: str,
    weekday: int,
    time: str,
    start_date: date,
    room: str,
    building: str,
    url: str,
) -> tuple[str, str]:
    language = language_of(language)
    student, course = _line(student_name), _line(course_name)
    teacher, room, building = _line(teacher_name), _line(room), _line(building)
    day, time = _WEEKDAYS[language][weekday], _line(time)
    if language == "cs":
        return "Nabídka místa v kurzu", _letter(
            language,
            _line(name),
            "nabízíme vám místo.",
            f"Žák: {student}\nKurz: {course}\nUčitel: {teacher}\n"
            f"Každý týden: {day} v {time}\nZačátek od: {day_text(start_date)}\n"
            f"Místo: {building}, učebna {room}",
            "Nabídku přijmete nebo odmítnete v rodinném účtu:",
            url,
        )
    return "We offer you a place", _letter(
        language,
        _line(name),
        "we can offer you a place.",
        f"Student: {student}\nCourse: {course}\nTeacher: {teacher}\n"
        f"Every week: {day} at {time}\nStarting from: {day_text(start_date)}\n"
        f"Where: {building}, room {room}",
        "Accept or decline the offer in your family account:",
        url,
    )


def _pupils(pupils: Iterable[tuple[str, str]]) -> list[str]:
    return [f"{_line(student)}: {_line(course)}" for student, course in pupils]


def cancellation_email(
    language: str,
    name: str,
    *,
    pupils: list[tuple[str, str]],
    teacher_name: str,
    starts_at: datetime,
    url: str,
) -> tuple[str, str]:
    language = language_of(language)
    _, day, _ = _moment(starts_at, language)
    when, who = _when(starts_at, language), "\n".join(_pupils(pupils))
    if language == "cs":
        return f"Zrušená lekce {day}", _letter(
            language,
            _line(name),
            "tato lekce je zrušená.",
            f"{who}\nTermín: {when}\nUčitel: {_line(teacher_name)}",
            "Podrobnosti najdete v rodinném účtu:",
            url,
        )
    return f"Lesson cancelled on {day}", _letter(
        language,
        _line(name),
        "this lesson is cancelled.",
        f"{who}\nWhen: {when}\nTeacher: {_line(teacher_name)}",
        "You find the details in your family account:",
        url,
    )


def cancellation_sms(
    language: str,
    *,
    pupils: list[tuple[str, str]],
    teacher_name: str,
    starts_at: datetime,
) -> str:
    language = language_of(language)
    _, day, time = _moment(starts_at, language)
    who = "; ".join(_pupils(pupils))
    if language == "cs":
        return (
            f"Songthrush: lekce {day} v {time} je zrušená. {who}. "
            f"Učitel: {_line(teacher_name)}."
        )
    return (
        f"Songthrush: the lesson on {day} at {time} is cancelled. {who}. "
        f"Teacher: {_line(teacher_name)}."
    )


def moved_email(
    language: str,
    name: str,
    *,
    pupils: list[tuple[str, str]],
    old_starts_at: datetime,
    new_starts_at: datetime,
    room: str,
    building: str,
    url: str,
) -> tuple[str, str]:
    language = language_of(language)
    who = "\n".join(_pupils(pupils))
    old, new = _when(old_starts_at, language), _when(new_starts_at, language)
    if language == "cs":
        return "Přesunutá lekce", _letter(
            language,
            _line(name),
            "lekce má nový termín.",
            f"{who}\nPůvodní termín: {old}\nNový termín: {new}\n"
            f"Místo: {_line(building)}, učebna {_line(room)}",
            "Rozvrh najdete v rodinném účtu:",
            url,
        )
    return "Lesson moved", _letter(
        language,
        _line(name),
        "a lesson has a new date.",
        f"{who}\nOld date: {old}\nNew date: {new}\n"
        f"Where: {_line(building)}, room {_line(room)}",
        "You find the timetable in your family account:",
        url,
    )


def makeup_email(
    language: str,
    name: str,
    *,
    student_name: str,
    teacher_name: str,
    starts_at: datetime,
    room: str,
    building: str,
    url: str,
) -> tuple[str, str]:
    language = language_of(language)
    when = _when(starts_at, language)
    student, teacher = _line(student_name), _line(teacher_name)
    if language == "cs":
        return "Náhradní lekce je rezervovaná", _letter(
            language,
            _line(name),
            "potvrzujeme rezervaci náhradní lekce.",
            f"Žák: {student}\nTermín: {when}\nUčitel: {teacher}\n"
            f"Místo: {_line(building)}, učebna {_line(room)}",
            "Rezervaci najdete v rodinném účtu:",
            url,
        )
    return "Your make-up lesson is booked", _letter(
        language,
        _line(name),
        "your make-up lesson is booked.",
        f"Student: {student}\nWhen: {when}\nTeacher: {teacher}\n"
        f"Where: {_line(building)}, room {_line(room)}",
        "You find the booking in your family account:",
        url,
    )


def placement_email(
    language: str,
    name: str,
    *,
    change: str,
    pupils: list[tuple[str, str]],
    since: date,
    teacher_name: str,
    weekday: int,
    time: str,
    room: str,
    building: str,
    url: str,
    ends: Iterable[tuple[str, str, date]] = (),
) -> tuple[str, str]:
    """`change` is "moved" (a new weekly time from `since`) or "ended". `ends`: (student,
    course, end date) of those whose end date a move changed."""
    language = language_of(language)
    who = "\n".join(_pupils(pupils))
    day, teacher = _WEEKDAYS[language][weekday], _line(teacher_name)
    time, room, building = _line(time), _line(room), _line(building)
    czech = language == "cs"
    link = "Podrobnosti najdete v rodinném účtu:" if czech else (
        "You find the details in your family account:"
    )
    if change == "ended":
        if czech:
            subject = "Konec lekcí"
            intro = f"od {day_text(since)} už tyto lekce nebudou."
        else:
            subject = "Your lessons end"
            intro = f"from {day_text(since)} these lessons no longer take place."
        return subject, _letter(language, _line(name), intro, who, link, url)
    last = "poslední lekce jsou před" if czech else "the last lessons are before"
    ending = "\n".join(
        f"{_line(student)} ({_line(course)}): {last} {day_text(end)}."
        for student, course, end in ends
    )
    if czech:
        return "Změna rozvrhu", _letter(
            language,
            _line(name),
            f"od {day_text(since)} se mění pravidelné lekce.",
            f"{who}\nKaždý týden: {day} v {time}\nUčitel: {teacher}\n"
            f"Místo: {building}, učebna {room}",
            ending,
            link,
            url,
        )
    return "Timetable change", _letter(
        language,
        _line(name),
        f"the weekly lessons change from {day_text(since)}.",
        f"{who}\nEvery week: {day} at {time}\nTeacher: {teacher}\n"
        f"Where: {building}, room {room}",
        ending,
        link,
        url,
    )


def restored_email(
    language: str,
    name: str,
    *,
    pupils: list[tuple[str, str]],
    teacher_name: str,
    starts_at: datetime,
    url: str,
) -> tuple[str, str]:
    """A cancellation by the school was taken back: the lesson counts as held."""
    language = language_of(language)
    _, day, _ = _moment(starts_at, language)
    when, who = _when(starts_at, language), "\n".join(_pupils(pupils))
    if language == "cs":
        return f"Zrušení lekce {day} neplatí", _letter(
            language,
            _line(name),
            "zrušení této lekce neplatí, lekce se počítá jako proběhlá.",
            f"{who}\nTermín: {when}\nUčitel: {_line(teacher_name)}",
            "Podrobnosti najdete v rodinném účtu:",
            url,
        )
    return f"The lesson of {day} was not cancelled", _letter(
        language,
        _line(name),
        "the cancellation of this lesson no longer applies; the lesson counts as held.",
        f"{who}\nWhen: {when}\nTeacher: {_line(teacher_name)}",
        "You find the details in your family account:",
        url,
    )


def reenrolment_email(
    language: str,
    name: str,
    *,
    pupils: list[tuple[str, str]],
    deadline: date,
    url: str,
) -> tuple[str, str]:
    language = language_of(language)
    who = "\n".join(_pupils(pupils))
    if language == "cs":
        return "Potvrďte místo na další pololetí", _letter(
            language,
            _line(name),
            "potvrďte prosím, zda budete v dalším pololetí pokračovat.",
            who,
            f"Potvrďte do {day_text(deadline)}. Nepotvrzené místo se potom uvolní.",
            "Potvrdit nebo odmítnout můžete v rodinném účtu:",
            url,
        )
    return "Confirm your place for next term", _letter(
        language,
        _line(name),
        "please tell us whether you go on next term.",
        who,
        f"Confirm by {day_text(deadline)}. After that an unconfirmed place is freed.",
        "Confirm or decline in your family account:",
        url,
    )


# The same words as the invoice on screen (web, `invoice.line.*`).
_INVOICE_LINES = {
    "cs": {
        "course": "{student}: {course}",
        "discount": "{student}: sleva 10 % na kurzy",
        "discount_back": "{student}: úprava slevy na kurzy",
        "money_back": "{student}: vrácení za lekci {date}, {course}",
        "rent": "{student}: nájemné, {course}",
        "deposit": "{student}: vratná kauce, {course}",
    },
    "en": {
        "course": "{student}: {course}",
        "discount": "{student}: 10 % off courses",
        "discount_back": "{student}: course discount adjusted",
        "money_back": "{student}: money back for the lesson of {date}, {course}",
        "rent": "{student}: instrument rent, {course}",
        "deposit": "{student}: returnable deposit, {course}",
    },
}


def invoice_line(line: Mapping, language: str) -> str:
    """One line of `billing.invoice_issued` in words, with its signed amount."""
    language = language_of(language)
    kind = line["kind"]
    if kind == "discount" and line["amount"] > 0:
        kind = "discount_back"
    lesson = line.get("lesson_date")
    words = _INVOICE_LINES[language].get(kind, "{student}: {course}")
    text = words.format(
        student=_line(line["student_name"]),
        course=_line(line["course_name"]),
        date=day_text(date.fromisoformat(lesson)) if lesson else "",
    )
    return f"{text}: {money(line['amount'], language)}"


def _how_to_pay(
    language: str,
    due_date: date,
    variable_symbol: str,
    account_name: str | None,
    account_number: str | None,
) -> str:
    """Due date, account (left out if the event had none) and variable symbol."""
    czech = language == "cs"
    lines = [f"{'Splatnost' if czech else 'Due date'}: {day_text(due_date)}"]
    if account_number:
        owner = f" ({_line(account_name)})" if account_name else ""
        lines.append(f"{'Číslo účtu' if czech else 'Account'}: {_line(account_number)}{owner}")
    lines.append(f"{'Variabilní symbol' if czech else 'Variable symbol'}: {_line(variable_symbol)}")
    return "\n".join(lines)


def _in_account(language: str, cards: bool) -> str:
    """The way to the invoice; card payment is offered only where there is one."""
    if language == "cs":
        offer = ", kde ji můžete zaplatit i kartou" if cards else ""
        return f"Fakturu najdete v rodinném účtu{offer}:"
    offer = ", where you can also pay it by card" if cards else ""
    return f"You find the invoice in your family account{offer}:"


def _school_details(language: str, address: str, company_id: str) -> str:
    """The school's address and company number, those that are set."""
    czech = language == "cs"
    lines = []
    if address:
        lines.append(f"{'Adresa školy' if czech else 'School address'}: {_line(address)}")
    if company_id:
        lines.append(f"{'IČO' if czech else 'Company ID'}: {_line(company_id)}")
    return "\n".join(lines)


def invoice_email(
    language: str,
    name: str,
    *,
    number: str,
    term_name: str,
    lines: list[Mapping],
    total: int,
    due_date: date,
    variable_symbol: str,
    account_name: str | None,
    account_number: str | None,
    url: str,
    cards: bool = True,
    school_address: str = "",
    school_company_id: str = "",
) -> tuple[str, str]:
    language = language_of(language)
    number, term = _line(number), _line(term_name)
    items = "\n".join(invoice_line(line, language) for line in lines)
    if total == 0:  # money back covers it all: nothing to say how to pay
        pay = (
            "Nic neplatíte: vrácené peníze pokryly celou částku."
            if language == "cs"
            else "There is nothing to pay: the money back covers the whole amount."
        )
        cards = False
    else:
        pay = _how_to_pay(language, due_date, variable_symbol, account_name, account_number)
    school = _school_details(language, school_address, school_company_id)
    if language == "cs":
        return f"Faktura {number}", _letter(
            language,
            _line(name),
            f"posíláme fakturu {number} ({term}).",
            items,
            f"Celkem: {money(total, language)}",
            pay,
            school,
            _in_account(language, cards),
            url,
        )
    return f"Invoice {number}", _letter(
        language,
        _line(name),
        f"here is invoice {number} ({term}).",
        items,
        f"Total: {money(total, language)}",
        pay,
        school,
        _in_account(language, cards),
        url,
    )


def reminder_email(
    language: str,
    name: str,
    *,
    number: str,
    total: int,
    outstanding: str,
    due_date: date,
    variable_symbol: str,
    account_name: str | None,
    account_number: str | None,
    url: str,
    cards: bool = True,
) -> tuple[str, str]:
    language = language_of(language)
    number = _line(number)
    pay = _how_to_pay(language, due_date, variable_symbol, account_name, account_number)
    if language == "cs":
        return f"Připomínka platby: faktura {number}", _letter(
            language,
            _line(name),
            f"faktura {number} je po splatnosti a zatím není celá zaplacená.",
            f"Celkem: {money(total, language)}\n"
            f"Zbývá uhradit: {money(outstanding, language)}",
            pay,
            _in_account(language, cards),
            url,
        )
    return f"Payment reminder: invoice {number}", _letter(
        language,
        _line(name),
        f"invoice {number} is past its due date and not yet paid in full.",
        f"Total: {money(total, language)}\nStill to pay: {money(outstanding, language)}",
        pay,
        _in_account(language, cards),
        url,
    )


def bulk_email(language: str, body: str, url: str) -> str:
    """The office's own text, kept as written, ending with the way to the choices."""
    label = "Nastavení zpráv" if language_of(language) == "cs" else "Message settings"
    text = body.replace("\r\n", "\n").replace("\r", "\n").rstrip()
    return f"{text}\n\n{label}: {url}\n"
