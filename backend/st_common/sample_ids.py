"""Fixed ids and names shared by the services' made-up sample data."""
import uuid


def sid(name: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"songthrush-sample/{name}"))


YEAR = sid("year-2026")
TERMS = (sid("term-2026-1"), sid("term-2026-2"))

# (name, what they teach)
TEACHERS = [(name, what) for name, what in zip(
    ["Anna Dvořáková", "Boris Černý", "Cecílie Horáková", "David Němec", "Eva Pokorná", "Filip Marek",
     "Gabriela Veselá", "Hynek Král", "Ivana Benešová", "Jakub Fiala", "Karolína Sedláčková", "Luboš Doležal",
     "Marie Zemanová", "Norbert Kolář", "Olga Navrátilová", "Pavel Čermák", "Radka Urbanová", "Šimon Vaněk",
     "Tereza Blažková", "Vojtěch Kříž", "Zdeňka Kovářová", "Alena Pospíšilová"],
    ["piano"] * 6 + ["violin"] * 3 + ["cello"] * 2 + ["guitar"] * 3 + ["flute"] * 2 + ["drums"] * 2
    + ["singing"] * 2 + ["theory"] * 2)]


def teacher_id(index: int) -> str:
    return sid(f"teacher-{index}")


def teacher_email(index: int) -> str:
    return f"teacher{index + 1}@example.com"
