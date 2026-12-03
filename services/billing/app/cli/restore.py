"""Run by `./songthrush restore` after the databases are back: apply the journal (R11)."""

from app.domain import journal
from common.config import load_settings
from common.db import Database
from common.serve import migrate


def main() -> None:
    settings = load_settings("billing")
    migrate()
    journal.DIRECTORY = f"{settings.journal_dir}/billing"
    with Database(settings.database_url).transaction() as session:
        added = journal.apply(session)
    print(f"billing: put back from the journal: {added}")


if __name__ == "__main__":
    main()
