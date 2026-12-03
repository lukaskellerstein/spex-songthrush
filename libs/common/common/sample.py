"""Fixed ids and people of the made-up sample data, the same in every service (FR-049)."""

import uuid

NAMESPACE = uuid.UUID("5c1d9f2e-7a3b-4c8e-9d41-2b6a0f5e8c17")
YEAR = "2026/27"


def sample_id(kind: str, key: object) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, f"{kind}:{key}")


# (name, what they teach): 22 teachers.
_TEACHING = ["piano"] * 5 + ["violin"] * 3 + ["cello"] * 2 + ["guitar"] * 3 + ["flute"] * 2
_TEACHING += ["drums"] * 2 + ["singing"] * 2 + ["group"] * 3
_FIRST = "Jana Petr Eva Tomáš Lucie Martin Hana Jan Ivana Pavel Alena".split()
_LAST = "Dvořák Novák Svoboda Černý Procházka Kučera Veselý Horák Němec Marek Pokorný".split()
TEACHERS = [
    (f"{_FIRST[n % 11]} {_LAST[(n * 3) % 11]}", teaches) for n, teaches in enumerate(_TEACHING)
]


def teacher_email(number: int) -> str:
    return f"teacher{number + 1}@sample.example.test"
