"""Texts of the messages, as pure functions (parents get cs or en, PRD A22)."""

from datetime import datetime

from songthrush_common.clock import PRAGUE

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
    """Subject and body; an unknown language gets Czech."""
    subject, body = _SIGNIN_LINK.get(language, _SIGNIN_LINK["cs"])
    local = expires_at.astimezone(PRAGUE)
    return subject, body.format(
        name=" ".join(name.split()),
        url=url,
        time=f"{local:%H:%M}",
        date=f"{local.day}. {local.month}. {local.year}",
    )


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
_WEEKDAYS = {
    "cs": ("pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"),
    "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
}


def _line(value: str) -> str:
    """Typed text on one line, so it cannot add lines of its own to a message."""
    return " ".join(value.split())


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
    """Subject and body; an unknown language gets Czech."""
    language = language if language in _TRIAL else "cs"
    subject, body = _TRIAL[language]
    local = starts_at.astimezone(PRAGUE)
    return subject, body.format(
        name=_line(name),
        student=_line(student_name),
        course=_line(course_name),
        teacher=_line(teacher_name),
        day=_WEEKDAYS[language][local.weekday()],
        date=f"{local.day}. {local.month}. {local.year}",
        time=f"{local:%H:%M}",
        minutes=minutes,
        room=_line(room),
        building=_line(building),
        url=url,
    )
