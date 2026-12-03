"""Made-up staff accounts. Run only by `./songthrush sample-data`."""
import os
import sys

from st_common.app import database_from_env
from st_common.sample_ids import TEACHERS, sid, teacher_email, teacher_id

from . import models, service


def load(s, password: str) -> None:
    def account(email, name, role, id):
        existing = s.get(models.Account, id)
        if existing is None:
            service.create_staff(s, email, name, role, password, id=id)
        else:  # a repeated run: the password printed now must work
            existing.password_hash = service.hash_password(password)

    for i, name in enumerate(("Kancelář Jana", "Kancelář Petr")):
        account(f"office{i + 1}@example.com", name, "office", sid(f"office-{i}"))
    for i, (name, _) in enumerate(TEACHERS):
        account(teacher_email(i), name, "teacher", teacher_id(i))


if __name__ == "__main__":
    password = os.environ.get("SAMPLE_PASSWORD") or sys.exit("SAMPLE_PASSWORD is not set")
    with database_from_env(models.Base).session() as session:
        load(session, password)
    print("Sample staff accounts created.")
