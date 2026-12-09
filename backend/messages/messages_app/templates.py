"""The texts parents get, in Czech and English."""
from datetime import date

INSTRUMENTS = {
    "piano": ("klavír", "piano"), "violin": ("housle", "violin"), "cello": ("violoncello", "cello"),
    "guitar": ("kytara", "guitar"), "flute": ("flétna", "flute"), "drums": ("bicí", "drums"),
    "singing": ("zpěv", "singing"),
}
WEEKDAYS = {"cs": ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"],
            "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
             "October", "November", "December"]


def day(value: str, lang: str) -> str:
    d = date.fromisoformat(value)
    if lang == "cs":
        return f"{WEEKDAYS['cs'][d.weekday()]} {d.day}. {d.month}. {d.year}"
    return f"{WEEKDAYS['en'][d.weekday()]} {d.day} {MONTHS_EN[d.month - 1]} {d.year}"


def course(value: dict, lang: str) -> str:
    if value.get("group"):
        return value["group"][lang]
    names = INSTRUMENTS.get(value.get("instrument"))
    return names[0 if lang == "cs" else 1] if names else ""


def czk(amount: int, lang: str) -> str:
    return f"{amount:,}".replace(",", " ") + (" Kč" if lang == "cs" else " CZK")


def _line(line: dict, lang: str) -> str:
    d, cs = line["details"], lang == "cs"
    kind = line["kind"]
    if kind == "course":
        text = f"{d['child']}: {course(d['course'], lang)}"
        if d["lessons"] < d["lessons_total"]:
            text += f" ({d['lessons']}/{d['lessons_total']} {'lekcí' if cs else 'lessons'})"
    elif kind == "discount":
        percent = d.get("percent", 10)  # invoices sent before the 15 % rule have no percent
        text = f"{d['child']}: {'sourozenecká sleva' if cs else 'discount for a second child'} {percent} %"
    elif kind == "rent":
        text = f"{d['child']}: {'půjčovné za nástroj' if cs else 'instrument rent'} {d['number']}"
    elif kind == "deposit":
        text = f"{d['child']}: {'kauce za nástroj' if cs else 'instrument deposit'} {d['number']}"
    else:
        text = (f"{d['child']}: {'vrácení za lekci' if cs else 'money back for the lesson'} "
                f"{day(d['date'], lang)}")
    return f"  {text}: {czk(line['amount'], lang)}"


def render(kind: str, lang: str, d: dict, base_url: str) -> tuple[str, str, str]:
    """(subject, email body, text message) for one event."""
    cs = lang == "cs"
    portal = f"{base_url}/portal"
    sms = ""
    what = course(d["course"], lang) if "course" in d else ""
    when = day(d["date"], lang) if "date" in d else ""
    where = f"{d.get('building', '')}, {d.get('room', '')}"
    if kind == "signin":
        subject = "Přihlášení do Songthrush" if cs else "Sign in to Songthrush"
        body = (f"Pro přihlášení otevřete tento odkaz. Platí {d['minutes']} minut a jen jednou:\n\n"
                f"{d['link']}\n\nPokud jste o odkaz nežádali, nic nedělejte."
                if cs else
                f"Open this link to sign in. It works once, for {d['minutes']} minutes:\n\n"
                f"{d['link']}\n\nIf you did not ask for it, do nothing.")
    elif kind == "offer":
        weekday = WEEKDAYS[lang][d["weekday"]]
        subject = f"{'Nabídka místa' if cs else 'A place is offered'}: {d['child_name']}, {what}"
        body = (f"Nabízíme místo pro: {d['child_name']}\nKurz: {what}\nKaždý týden: {weekday} v {d['start']}\n"
                f"Učitel: {d['teacher_name']}\nMísto: {where}\nOd: {day(d['start_date'], lang)}\n\n"
                f"Místo přijměte nebo odmítněte zde: {portal}"
                if cs else
                f"We offer a place for {d['child_name']}\nCourse: {what}\nEvery week: {weekday} at {d['start']}\n"
                f"Teacher: {d['teacher_name']}\nWhere: {where}\nFrom: {day(d['start_date'], lang)}\n\n"
                f"Accept or decline the place here: {portal}")
    elif kind == "trial":
        subject = f"{'Pozvánka na zkušební hodinu' if cs else 'Invitation to a free trial lesson'}: {d['child_name']}"
        body = (f"Zveme na zkušební hodinu zdarma.\n{d['child_name']}, {what}\n{when} v {d['start']}\n"
                f"Učitel: {d['teacher_name']}\nMísto: {where}"
                if cs else
                f"We invite you to a free trial lesson.\n{d['child_name']}, {what}\n{when} at {d['start']}\n"
                f"Teacher: {d['teacher_name']}\nWhere: {where}")
    elif kind == "continuation":
        names = "\n".join(f"  {c['child_name']}: {course(c['course'], lang)}" for c in d["children"])
        subject = "Pokračujete v příštím pololetí?" if cs else "Do you go on next term?"
        body = (f"Potvrďte prosím do {day(d['deadline'], lang)}, že pokračujete:\n{names}\n\n"
                f"Kdo potvrdí včas, má stejný čas i učitele. Po tomto dni místo nabídneme dalším.\n{portal}"
                if cs else
                f"Please confirm by {day(d['deadline'], lang)} that you go on:\n{names}\n\n"
                f"If you confirm in time you keep the same time and teacher. After that day the place "
                f"goes to the waiting list.\n{portal}")
        if d.get("unpaid"):
            body += ("\n\nMáte fakturu po splatnosti. Potvrdit pokračování lze až po jejím zaplacení." if cs else
                     "\n\nYou have an overdue invoice. You can confirm only after it is paid.")
    elif kind == "cancelled":
        subject = f"{'Zrušená lekce' if cs else 'Lesson cancelled'}: {d['child_name']}, {when}"
        body = (f"Lekce je zrušená.\n{d['child_name']}, {what}\n{when} v {d['start']}, {d['teacher_name']}\n\n"
                f"Za zrušenou individuální lekci máte náhradní hodinu: {portal}\n"
                f"Skupinovou lekci přesuneme na jiný termín."
                if cs else
                f"A lesson is cancelled.\n{d['child_name']}, {what}\n{when} at {d['start']}, {d['teacher_name']}\n\n"
                f"A cancelled individual lesson gets a make-up lesson: {portal}\n"
                f"A cancelled group lesson will be moved to another date.")
        sms = (f"Songthrush: dnes {d['start']} je zrušená lekce ({d['child_name']}, {what})."
               if cs else
               f"Songthrush: today's {d['start']} lesson is cancelled ({d['child_name']}, {what}).")
    elif kind == "restored":
        subject = f"{'Lekce se přece koná' if cs else 'The lesson takes place after all'}: {d['child_name']}, {when}"
        body = (f"Zrušení bylo omylem. Lekce se koná:\n{d['child_name']}, {what}\n{when} v {d['start']}, "
                f"{d['teacher_name']}\nMísto: {where}"
                if cs else
                f"The cancellation was a mistake. The lesson takes place:\n{d['child_name']}, {what}\n"
                f"{when} at {d['start']}, {d['teacher_name']}\nWhere: {where}")
        sms = (f"Songthrush: dnešní lekce v {d['start']} se přece koná ({d['child_name']}, {what})."
               if cs else
               f"Songthrush: today's {d['start']} lesson takes place after all ({d['child_name']}, {what}).")
    elif kind == "moved":
        subject = f"{'Náhradní termín skupinové lekce' if cs else 'New date for a group lesson'}: {d['child_name']}"
        body = (f"Zrušená lekce z {day(d['old_date'], lang)} ({what}) bude {when} v {d['start']}.\nMísto: {where}"
                if cs else
                f"The cancelled lesson of {day(d['old_date'], lang)} ({what}) will be on {when} at "
                f"{d['start']}.\nWhere: {where}")
    elif kind == "makeup":
        subject = f"{'Náhradní hodina je objednaná' if cs else 'Make-up lesson booked'}: {d['child_name']}"
        body = (f"{d['child_name']}, {what}\n{when} v {d['start']}\nUčitel: {d['teacher_name']}\nMísto: {where}"
                if cs else
                f"{d['child_name']}, {what}\n{when} at {d['start']}\nTeacher: {d['teacher_name']}\nWhere: {where}")
    elif kind in ("summer_booked", "summer_cancelled"):
        days = f"{day(d['first_day'], lang)} – {day(d['last_day'], lang)}"
        facts = (f"{d['child_name']}\n{days}\n{'každý den' if cs else 'every day'} {d['start']}–{d['end']}\n"
                 f"{'Místo' if cs else 'Where'}: {where}")
        if kind == "summer_booked":
            subject = f"{'Letní kurz: místo je zaplacené' if cs else 'Summer course: your place is booked'}: {d['child_name']}"
            body = (f"{facts}\n\nZaplaceno kartou: {czk(d['amount'], lang)}\n\n"
                    f"Pokud týden před začátkem nebude přihlášeno alespoň 6 dětí, kurz zrušíme a peníze "
                    f"vrátíme na kartu."
                    if cs else
                    f"{facts}\n\nPaid by card: {czk(d['amount'], lang)}\n\n"
                    f"If fewer than 6 children have booked a week before the start, we cancel the course and "
                    f"the money goes back to your card.")
        else:
            why = {
                "too_few": ("Letní kurz rušíme, protože se nepřihlásilo dost dětí.",
                            "We cancel the summer course because too few children have booked."),
                "school": ("Letní kurz rušíme.", "We cancel the summer course."),
                "full": ("Platba přišla pozdě a kurz je už plný, místo proto nemáte.",
                         "The payment came too late and the course is full, so you have no place."),
                "closed": ("Platbu už nebylo možné přijmout, místo za ni proto nevzniklo.",
                           "The payment could no longer be accepted, so it gives no place."),
            }[d["reason"]][0 if cs else 1]
            subject = f"{'Letní kurz: peníze vracíme' if cs else 'Summer course: your money goes back'}: {d['child_name']}"
            body = (f"{why}\n\n{facts}\n\nČástku {czk(d['amount'], lang)} vracíme na kartu, kterou jste platili."
                    if cs else
                    f"{why}\n\n{facts}\n\n{czk(d['amount'], lang)} goes back to the card you paid with.")
    elif kind in ("invoice", "reminder"):
        lines = "\n".join(_line(x, lang) for x in d["lines"])
        payment = (
            f"Částka: {czk(d['total'], lang)}\nSplatnost: {day(d['due_on'], lang)}\n"
            f"Účet: {d['bank_account']}\nVariabilní symbol: {d['variable_symbol']}\n"
            f"Zaplatit můžete i kartou: {portal}"
            if cs else
            f"Amount: {czk(d['total'], lang)}\nDue: {day(d['due_on'], lang)}\n"
            f"Account: {d['bank_account']}\nVariable symbol: {d['variable_symbol']}\n"
            f"You can also pay by card: {portal}")
        if kind == "invoice":
            subject = f"{'Faktura' if cs else 'Invoice'} {d['number']}"
            body = f"{'Faktura' if cs else 'Invoice'} {d['number']}, {d['term']}\n\n{lines}\n\n{payment}"
        else:
            subject = f"{'Připomínka platby' if cs else 'Payment reminder'}: {d['number']}"
            intro = ("Zatím jsme nedostali platbu za fakturu." if cs
                     else "We have not received the payment for this invoice yet.")
            body = f"{intro}\n\n{'Faktura' if cs else 'Invoice'} {d['number']}\n{payment}"
    else:
        raise ValueError(kind)
    sign = "\n\nSongthrush, hudební škola v Brně" if cs else "\n\nSongthrush, music school in Brno"
    return subject, body + sign, sms
