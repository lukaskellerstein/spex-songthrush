"""Made-up people for the sample data. Every service derives the same ids from the same keys."""
import secrets
import uuid

NAMESPACE = uuid.UUID("5d1f6c3a-0000-4000-8000-5047b3a5e001")


def uid(key: str) -> str:
    return str(uuid.uuid5(NAMESPACE, key))


def random_password() -> str:
    return "demo-" + secrets.token_hex(5)


DIRECTOR = ("reditel@songthrush.example", "Radka Ředitelová")
OFFICE = [("kancelar1@songthrush.example", "Olga Kancelářová"),
          ("kancelar2@songthrush.example", "Ondřej Úředník")]

# name, what they teach
_TEACHERS = [
    ("Alena Dvořáková", ["piano"]), ("Bohumil Král", ["piano"]), ("Cecílie Malá", ["piano", "songbirds"]),
    ("David Pokorný", ["piano", "theory"]), ("Eva Horáková", ["piano"]), ("Filip Němec", ["violin"]),
    ("Gabriela Veselá", ["violin", "ensemble"]), ("Hynek Marek", ["violin"]), ("Ivana Pospíšilová", ["cello"]),
    ("Jan Hájek", ["cello", "ensemble"]), ("Kateřina Jelínková", ["guitar"]), ("Libor Růžička", ["guitar"]),
    ("Marie Benešová", ["guitar"]), ("Norbert Fiala", ["flute"]), ("Olina Sedláčková", ["flute", "songbirds"]),
    ("Pavel Doležal", ["drums"]), ("Quido Zeman", ["drums"]), ("Renata Kolářová", ["singing"]),
    ("Stanislav Navrátil", ["singing", "theory"]), ("Tereza Čermáková", ["singing", "songbirds"]),
    ("Urban Urban", ["theory", "piano"]), ("Věra Vaňková", ["violin", "theory"]),
]


def teachers() -> list[dict]:
    return [
        {"id": uid(f"teacher-{i}"), "name": name, "teaches": teaches,
         "email": f"ucitel{i + 1:02d}@songthrush.example", "phone": f"+420 600 100 {i + 1:03d}"}
        for i, (name, teaches) in enumerate(_TEACHERS)
    ]
