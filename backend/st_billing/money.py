"""Whole crowns, always rounded down."""


def part_price(term_price: int, lessons_left: int, lessons_total: int) -> int:
    return term_price * lessons_left // lessons_total


def lesson_value(term_price: int, lessons_total: int) -> int:
    return term_price // lessons_total


def sibling_discount(totals: dict[str, int]) -> int:
    """The child with the highest total pays in full; each other child pays 90 %."""
    if len(totals) < 2:
        return 0
    full = max(totals, key=lambda k: totals[k])
    return sum(t - t * 9 // 10 for child, t in totals.items() if child != full)
