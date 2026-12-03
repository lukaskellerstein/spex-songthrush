"""The money rules. All amounts are whole CZK and round down."""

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


def sibling_discounts(course_totals: dict[str, int]) -> dict[str, int]:
    """The child with the highest total for the term pays the full price. Every other child
    gets 10 % off their courses. {child: total} -> {child: discount}."""
    if len(course_totals) < 2:
        return {}
    top = max(course_totals, key=lambda child: (course_totals[child], child))
    return {child: total - total * 90 // 100
            for child, total in course_totals.items() if child != top and total > 0}


def teacher_pay(individual_minutes: int, group_minutes: int, individual_rate: int, group_rate: int) -> int:
    return (individual_minutes * individual_rate + group_minutes * group_rate) // 60


def variable_symbol(number: str) -> str:
    return number.replace("-", "")
