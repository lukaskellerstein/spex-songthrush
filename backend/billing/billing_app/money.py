"""The money rules. All amounts are whole CZK and round down."""
from datetime import date

PRICE_CODES = ["individual-30", "individual-45", "individual-60", "theory", "songbirds", "ensemble",
               "instrument-rent", "instrument-deposit"]


def course_charge(price: int, lessons_billable: int, lessons_total: int) -> int:
    """A whole term costs the term price; a late starter pays for the lessons that are left."""
    if lessons_total <= 0 or lessons_billable <= 0:
        return 0
    return price * min(lessons_billable, lessons_total) // lessons_total


def lesson_value(price: int, lessons_total: int) -> int:
    """What one lesson is worth, for money back."""
    return price // lessons_total if lessons_total > 0 else 0


# The family discount changed for the terms that start on or after this day. A term is
# billed by the rule of its start date, so earlier terms (and the invoices already sent
# for them) keep the old rule.
FAMILY_DISCOUNT_15_FROM = date(2027, 2, 1)


def sibling_rule(term_start: date) -> tuple[int, tuple[str, ...]]:
    """(percent off, the kinds of invoice line it applies to) for a term."""
    if term_start >= FAMILY_DISCOUNT_15_FROM:
        return 15, ("course", "rent")
    return 10, ("course",)


def sibling_discounts(totals: dict[str, int], percent: int = 10) -> dict[str, int]:
    """The child with the highest total for the term pays the full price. Every other child
    gets `percent` off. {child: total} -> {child: discount}."""
    if len(totals) < 2:
        return {}
    top = max(totals, key=lambda child: (totals[child], child))
    return {child: total - total * (100 - percent) // 100
            for child, total in totals.items() if child != top and total > 0}


def teacher_pay(individual_minutes: int, group_minutes: int, individual_rate: int, group_rate: int) -> int:
    return (individual_minutes * individual_rate + group_minutes * group_rate) // 60


def variable_symbol(number: str) -> str:
    return number.replace("-", "")
