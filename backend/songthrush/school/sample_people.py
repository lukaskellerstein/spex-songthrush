"""22 made-up teachers and 40 made-up families, with example.com emails and phone
numbers that no one has. Adds what is missing; never changes what is there."""

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import events
from songthrush.common.fields import ACCOUNT_REQUESTED
from songthrush.school.families import FamilyData, StudentData, save_family
from songthrush.school.models import Building, Family, GroupCourse, Instrument, Staff
from songthrush.school.teachers import new_staff

TEACHERS = 22
FAMILIES = 40

FIRST = [
    "Adéla",
    "Filip",
    "Klára",
    "Matěj",
    "Tereza",
    "Ondřej",
    "Anna",
    "Jakub",
    "Lucie",
    "Vojtěch",
]
LAST = [
    "Dvořák",
    "Svoboda",
    "Černý",
    "Procházka",
    "Kučera",
    "Veselý",
    "Horák",
    "Němec",
    "Marek",
    "Pospíšil",
    "Hájek",
]
ENGLISH = ["Smith", "Brown", "Taylor", "Wilson", "Walker"]


def _teachers(db: Session) -> None:
    instruments = list(db.scalars(select(Instrument.id).order_by(Instrument.id)))
    groups = list(db.scalars(select(GroupCourse.id).order_by(GroupCourse.id)))
    buildings = list(db.scalars(select(Building).order_by(Building.id)))
    present = set(db.scalars(select(Staff.email)))
    for n in range(TEACHERS):
        email = f"teacher{n + 1:02d}@example.com"
        if email in present:
            continue
        teacher = new_staff(str(uuid.uuid4()))
        teacher.email = email
        teacher.name = f"{FIRST[n % len(FIRST)]} {LAST[n % len(LAST)]}"
        teacher.role = "teacher"
        teacher.active = True
        teacher.phone = f"+420 000 100 {n + 1:03d}"
        teacher.instruments = [instruments[n % len(instruments)]]
        teacher.groups = [groups[n]] if n < len(groups) else []
        # Two or three afternoons; every third teacher has one of them in the second building.
        days = [n % 4, (n + 2) % 4] + ([4] if n % 2 == 0 else [])
        hours = []
        for position, day in enumerate(sorted(days)):
            building = buildings[1 if position == 0 and n % 3 == 0 else 0]
            for opening in building.hours:
                if opening["weekday"] == day:
                    hours.append(
                        {
                            "building_id": building.id,
                            "weekday": day,
                            "start": opening["opens"],
                            "end": opening["closes"],
                        }
                    )
        teacher.hours = hours
        db.add(teacher)
        events.publish(
            db,
            ACCOUNT_REQUESTED,
            {"account_id": teacher.id, "email": email, "name": teacher.name, "role": "teacher"},
        )


def _families(db: Session) -> None:
    present = set(db.scalars(select(Family.email)))
    for n in range(FAMILIES):
        email = f"family{n + 1:02d}@example.com"
        if email in present:
            continue
        english = n % 8 == 7
        surname = ENGLISH[n // 8] if english else LAST[(n * 3) % len(LAST)]
        parent = f"{FIRST[(n + 4) % len(FIRST)]} {surname}"
        if n % 10 == 9:  # an adult student
            students = [StudentData(name=parent, birth_date=date(1960 + n, 3, 1 + n % 28))]
        else:
            students = [
                StudentData(
                    name=f"{FIRST[(n + child * 3) % len(FIRST)]} {surname}",
                    birth_date=date(2010 + (n + child * 4) % 12, 1 + n % 12, 1 + n % 28),
                    photo=n % 4 != 0,
                )
                for child in range(2 if n % 3 == 0 else 1)
            ]
        data = FamilyData(
            email=email,
            name=parent,
            phone=f"+420 000 200 {n + 1:03d}",
            language="en" if english else "cs",
            students=students,
        )
        save_family(db, Family(account_id=str(uuid.uuid4())), data)


def load(db: Session) -> None:
    _teachers(db)
    _families(db)
