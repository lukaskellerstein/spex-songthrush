"""Run by `./songthrush restore` after the databases are back: apply the journal (R11)."""

from app.domain import journal
from app.jobs import erasure
from common.config import load_settings
from common.db import Database
from common.serve import migrate


def main() -> None:
    settings = load_settings("school")
    migrate()
    journal.DIRECTORY = f"{settings.journal_dir}/school"
    db = Database(settings.database_url)
    with db.transaction() as session:
        months = journal.apply_months(session)
    with db.transaction() as session:
        families = journal.families_to_erase(session)
        for family in families:
            erasure.erase(session, family)
    print(f"school: closed months put back: {months}, families erased again: {len(families)}")


if __name__ == "__main__":
    main()
