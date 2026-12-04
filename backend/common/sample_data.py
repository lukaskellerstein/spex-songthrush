"""The same made-up teachers have the same ids in identity and in school."""

import uuid

NAMESPACE = uuid.UUID("5a3f0c1e-9d1b-4e53-9a5c-2b6a1f4e7c10")


def sample_id(key: str) -> str:
    return str(uuid.uuid5(NAMESPACE, key))


FIRST_NAMES = ["Eliška", "Jakub", "Anna", "Jan", "Tereza", "Matyáš", "Adéla", "Vojtěch", "Sofie",
               "Filip", "Natálie", "Ondřej", "Viktorie", "Adam", "Ella", "Tomáš", "Julie",
               "Lukáš", "Emma", "Daniel", "Klára", "Šimon"]
SURNAMES = ["Novák", "Svoboda", "Dvořák", "Černý", "Procházka", "Kučera", "Veselý", "Horák",
            "Němec", "Pokorný", "Marek", "Pospíšil", "Hájek", "Král", "Jelínek", "Růžička",
            "Beneš", "Fiala", "Sedláček", "Doležal", "Zeman", "Kolář", "Navrátil", "Čermák",
            "Urban", "Vaněk", "Blažek", "Kříž", "Kovář", "Bartoš", "Vlček", "Musil", "Šimek",
            "Smith", "Brown", "Wilson", "Taylor", "Müller", "Rossi", "Kowalski"]

# (key, name) of the 22 teachers.
TEACHERS = [
    (f"teacher-{i + 1}", f"{FIRST_NAMES[i]} {SURNAMES[(i * 7 + 3) % len(SURNAMES)]}")
    for i in range(22)
]


def teacher_email(key: str) -> str:
    return f"{key}@songthrush.example"
