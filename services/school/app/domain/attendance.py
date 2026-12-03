"""Excuses and marks (FR-020, FR-021, R16)."""

from datetime import datetime, timedelta

NOTICE = timedelta(hours=24)
# "Cancelled by the school" comes from the office cancelling the lesson, never from marking.
TEACHER_MARKS = frozenset({"attended", "excused", "not_excused", "cancelled_teacher"})


def in_time(starts_at: datetime, received_at: datetime) -> bool:
    """24 real hours or more; instants, so a clock change makes no difference."""
    return starts_at - received_at >= NOTICE


def allowed_marks(excused_in_time: bool | None) -> frozenset[str]:
    """None: the parent sent no excuse."""
    if excused_in_time is None:
        return TEACHER_MARKS
    return TEACHER_MARKS - {"not_excused" if excused_in_time else "excused"}
