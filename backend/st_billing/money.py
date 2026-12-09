"""Whole crowns, always rounded down."""


def part_price(term_price: int, lessons_left: int, lessons_total: int) -> int:
    return term_price * lessons_left // lessons_total


def lesson_value(term_price: int, lessons_total: int) -> int:
    return term_price // lessons_total


def sibling_discount(totals: dict[str, int], percent: int = 10) -> int:
    """The child with the highest total pays in full; each other child pays (100 - percent) %."""
    if len(totals) < 2:
        return 0
    full = max(totals, key=lambda k: totals[k])
    return sum(t - t * (100 - percent) // 100 for child, t in totals.items() if child != full)
