"""Every message to parents, in Czech and in English."""
import os
from datetime import date

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
WEEKDAYS_CS = ("v pondělí", "v úterý", "ve středu", "ve čtvrtek", "v pátek", "v sobotu", "v neděli")
WEEKDAYS_EN = ("Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays")

T = {
    "signin": {
        "cs": ("Přihlášení do Songthrush", "Přihlaste se tímto odkazem (platí 30 minut, jen jednou):\n{link}"),
        "en": ("Sign in to Songthrush", "Sign in with this link (valid for 30 minutes, once):\n{link}")},
    "place_offered": {
        "cs": ("Nabídka místa: {course}", "Pro {student_name} máme místo: {course}, {teacher_name}, {weekday} v "
               "{time}, od {date}.\nPřijměte nebo odmítněte ho prosím na {url}"),
        "en": ("A place for {student_name}: {course}", "We can offer {student_name} a place: {course} with "
               "{teacher_name}, {weekday} at {time}, from {date}.\nPlease accept or decline it at {url}")},
    "reenrolment": {
        "cs": ("Pokračujete? Potvrďte do {date}", "Pokračuje {student_name} v dalším pololetí? ({course}, "
               "{teacher_name}, {weekday} v {time})\nPotvrďte prosím do {date} na {url}. Bez potvrzení místo "
               "připadne dalším zájemcům."),
        "en": ("Do you continue? Please confirm by {date}", "Does {student_name} continue next term? ({course} with "
               "{teacher_name}, {weekday} at {time})\nPlease confirm by {date} at {url}. Without that the place "
               "goes to the waiting list.")},
    "held": {
        "cs": ("Místo na další pololetí čeká na platbu", "{student_name} má neuhrazenou fakturu více než 30 dní po "
               "splatnosti, proto zatím nemůžeme místo na další pololetí nabídnout ({course}, {teacher_name}, "
               "{weekday} v {time}).\nČas držíme do {date}. Po zaplacení vám hned pošleme nabídku k potvrzení. "
               "Zaplatit můžete na {url}"),
        "en": ("The place for next term is waiting for a payment", "An invoice is unpaid more than 30 days after its "
               "due date, so we cannot yet offer {student_name} a place next term ({course} with {teacher_name}, "
               "{weekday} at {time}).\nWe hold the time until {date}. Once you pay, we send you the offer to confirm. "
               "You can pay at {url}")},
    "lapsed": {
        "cs": ("Místo nebylo potvrzeno", "Do {date} jsme nedostali potvrzení, místo pro {student_name} ({course}, "
               "{weekday} v {time}) jsme proto uvolnili. Pokud je to omyl, ozvěte se prosím kanceláři."),
        "en": ("The place was not confirmed", "We had no confirmation by {date}, so the place of {student_name} "
               "({course}, {weekday} at {time}) has been released. If this is a mistake, please contact the office.")},
    "lesson_cancelled": {
        "cs": ("Zrušená lekce {date}", "Lekce ({course}, {student_name}) dne {date} v {time} s učitelem "
               "{teacher_name} je zrušena.\nPodrobnosti: {url}"),
        "en": ("Lesson cancelled on {date}", "The {course} lesson of {student_name} on {date} at {time} with "
               "{teacher_name} is cancelled.\nDetails: {url}")},
    "makeup_booked": {
        "cs": ("Náhradní lekce {date}", "Náhradní lekce ({course}, {student_name}) je rezervována na {date} v "
               "{time}, učitel {teacher_name}."),
        "en": ("Make-up lesson on {date}", "A make-up lesson ({course}, {student_name}) is booked for {date} at "
               "{time} with {teacher_name}.")},
    "invoice": {
        "cs": ("Faktura {number}", "Vystavili jsme fakturu {number} na {total} CZK, splatnou {date}.\nPlaťte "
               "převodem na účet {account}, variabilní symbol {vs}, nebo kartou na {url}"),
        "en": ("Invoice {number}", "Invoice {number} for {total} CZK is due on {date}.\nPay by bank transfer to "
               "{account} with variable symbol {vs}, or by card at {url}")},
    "reminder": {
        "cs": ("Připomínka: faktura {number}", "Faktura {number} je po splatnosti ({date}). Zbývá {total} CZK.\n"
               "Účet {account}, variabilní symbol {vs}, nebo kartou na {url}"),
        "en": ("Reminder: invoice {number}", "Invoice {number} was due on {date}. {total} CZK is still to be paid.\n"
               "Account {account}, variable symbol {vs}, or by card at {url}")},
    "sms_cancelled": {
        "cs": ("", "Songthrush: dnesni lekce v {time} ({student_name}, {teacher_name}) je zrusena."),
        "en": ("", "Songthrush: today's lesson at {time} ({student_name}, {teacher_name}) is cancelled.")},
}


def _date(value: str, language: str) -> str:
    d = date.fromisoformat(value)
    return f"{d.day}. {d.month}. {d.year}" if language == "cs" else f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def render(key: str, language: str, values: dict) -> tuple[str, str]:
    language = language if language in ("cs", "en") else "cs"
    v = {**values, "url": os.environ.get("PUBLIC_URL", "http://localhost:8080"),
         "account": os.environ.get("BANK_ACCOUNT", "000000-0000000000/0000")}
    for name in ("date", "due"):
        if name in v:
            v[name] = _date(str(v[name]), language)
    if "due" in v:
        v["date"] = v["due"]
    if "course_cs" in v:
        v["course"] = v[f"course_{language}"]
    if "weekday" in v:
        v["weekday"] = (WEEKDAYS_CS if language == "cs" else WEEKDAYS_EN)[v["weekday"]]
    if "total" in v:
        v["total"] = f"{v['total']:,}".replace(",", " ")
    subject, body = T[key][language]
    return subject.format(**v), body.format(**v)
