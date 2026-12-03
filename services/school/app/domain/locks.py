"""A closed month never changes (FR-037).

The database itself refuses writes to lessons and marks of a locked month (migration
school_month_lock), so no way of writing can forget it."""

from sqlalchemy.exc import DBAPIError

LOCKED = "ST423"  # the SQL state the database raises
COUNTED = ("attended", "excused", "not_excused")  # the marks a teacher is paid for


def is_locked_error(error: DBAPIError) -> bool:
    return getattr(error.orig, "sqlstate", None) == LOCKED
